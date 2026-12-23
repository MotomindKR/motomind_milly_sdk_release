"""Cross-check the wheel-installed Milly model with headless MuJoCo."""
import logging
from pathlib import Path
from time import monotonic
import xml.etree.ElementTree as ET

import mujoco
import numpy as np
import pytest
import yaml

import motomind_milly as mm
from motomind_milly import _core, _motion_gravity, profile
from motomind_milly.mode_supervisor import Mode
from motomind_robot_model import RobotModel
from virtual_feedback import feedback_frame


ROOT = Path(__file__).resolve().parents[2]
JOINTS = tuple(f'joint_{i}' for i in range(1, 7))
START = np.array([0.0, -0.7, -0.6, 0.0, 0.2, 0.0])


def load_mujoco_arm(urdf, calibration):
    """Use the distributed URDF and STL collision meshes without modifying them."""
    robot = ET.fromstring(urdf.read_bytes())
    links = {link.attrib['name']: link for link in robot.findall('link')}
    assets = {}
    for link in links.values():
        # The colored DAE meshes are used by RViz. The MuJoCo URDF importer
        # uses the existing collision STL meshes for this headless physics test.
        for visual in link.findall('visual'):
            link.remove(visual)
        for mesh in link.findall('collision/geometry/mesh'):
            uri = mesh.attrib['filename']
            assert uri.startswith('package://milly_description/meshes/'), uri
            path = ROOT / uri.removeprefix('package://')
            assets[path.name] = path.read_bytes()
            mesh.set('filename', path.name)
    assert assets, 'the model has no collision meshes'
    for joint in robot.findall('joint'):
        name = joint.attrib['name']
        if calibration and name in calibration:
            inertial = links[joint.find('child').attrib['link']].find('inertial')
            values = calibration[name]
            inertial.find('mass').set('value', str(values['mass']))
            inertial.find('origin').set('xyz', ' '.join(map(str, values['com'])))
        if name not in JOINTS:
            # Retain finger mass at zero without inventing a gripper transmission.
            joint.set('type', 'fixed')
            for child in joint.findall('*'):
                if child.tag in {'limit', 'axis', 'mimic', 'dynamics'}:
                    joint.remove(child)
    model = mujoco.MjModel.from_xml_string(ET.tostring(robot, encoding='unicode'), assets)
    assert model.nq == model.nv == len(JOINTS) and model.nmesh == len(assets)
    model.opt.timestep = 0.001
    model.opt.gravity[:] = (0, 0, -9.81)
    model.geom_contype[:] = 0
    model.geom_conaffinity[:] = 0
    model.dof_damping[:] = 0
    model.dof_frictionloss[:] = 0
    # Match the development gravity experiment's numerical armature.
    model.dof_armature[:] = 0.05
    return model


@pytest.mark.parametrize('use_factory_fit', [False, True], ids=['urdf-inertials', 'factory-fit'])
def test_mujoco_gravity_and_motion(use_factory_fit, record_property, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # Keep simulator diagnostic files in the test directory.
    urdf = Path(mm.milly_urdf())
    assert urdf.read_bytes() == (ROOT/'milly_description/urdf/MILLY.urdf').read_bytes()
    rm = RobotModel(str(urdf))
    calibration = None
    if use_factory_fit:
        profile.load_factory_gravity_calibration(rm)
        calibration = yaml.safe_load(profile.FACTORY_GRAVITY_CALIBRATION.read_bytes())['inertia_params']
    plant = load_mujoco_arm(urdf, calibration)
    data = mujoco.MjData(plant)
    joint_ids = [mujoco.mj_name2id(plant, mujoco.mjtObj.mjOBJ_JOINT, name) for name in JOINTS]
    assert min(joint_ids) >= 0 and len(set(joint_ids)) == len(JOINTS)
    pos = plant.jnt_qposadr[joint_ids]
    vel = plant.jnt_dofadr[joint_ids]
    bounds = plant.jnt_range[joint_ids]

    def gravity_at(pose):
        by_name = rm.gravity_by_joint(dict(zip(JOINTS, pose)))
        return np.array([by_name[name] for name in JOINTS])

    # Static torque agreement, then a one-second integration against that
    # same released model. Contact/friction are disabled to isolate gravity.
    rng = np.random.default_rng(0)
    poses = [np.zeros(6), START, *rng.uniform(bounds[:, 0] + 0.15, bounds[:, 1] - 0.15, (50, 6))]
    max_error = 0.0
    for pose in poses:
        data.qpos[pos] = pose
        mujoco.mj_forward(plant, data)
        max_error = max(max_error, float(np.max(abs(data.qfrc_bias[vel] - gravity_at(pose)))))
    record_property('mujoco', mujoco.__version__)
    record_property('sampled_poses', len(poses))
    record_property('max_gravity_error_nm', max_error)
    assert max_error < 1e-8

    drifts = {}
    for compensate in (False, True):
        mujoco.mj_resetData(plant, data)
        data.qpos[pos] = START
        for _ in range(1000):
            data.qfrc_applied[vel] = -data.qvel[vel]
            if compensate:
                data.qfrc_applied[vel] += gravity_at(data.qpos[pos])
            mujoco.mj_step(plant, data)
        assert data.time == pytest.approx(1.0), 'simulation reset after becoming unstable'
        assert np.isfinite(data.qpos).all() and np.isfinite(data.qvel).all()
        drifts[compensate] = float(np.max(abs(data.qpos[pos] - START)))
    record_property('max_displacement_uncompensated_rad', drifts[False])
    record_property('max_displacement_compensated_rad', drifts[True])
    assert drifts[False] > 0.05
    assert drifts[True] < 1e-5


def receive_pose(rig, pose, velocity, torque, sample):
    # Alternating a valid telemetry value acknowledges each complete batch.
    temperature = 32 + sample % 2
    feedback = zip(range(1, 7), pose, velocity, torque)
    for axis, position, speed, effort in feedback:
        rig.fake.push_receive_frame(feedback_frame(axis, position, speed, effort, temperature))
    rig.fake.push_receive_frame(feedback_frame(7, 0.3, 0.0, 0.0, temperature))
    deadline = monotonic() + 1.0
    while monotonic() < deadline:
        states = sorted(rig.manager.states(), key=lambda state: state.id)
        if len(states) == 7 and all(state.temperature == temperature for state in states):
            return states
    pytest.fail('Fake CAN did not decode all seven feedback frames')


@pytest.mark.parametrize('seed', [17, 43])
def test_mujoco_random_trajectory_from_can_feedback(seed, record_property, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    urdf = Path(mm.milly_urdf())
    calibration = yaml.safe_load(profile.FACTORY_GRAVITY_CALIBRATION.read_bytes())['inertia_params']
    plant = load_mujoco_arm(urdf, calibration)
    data, reference = mujoco.MjData(plant), mujoco.MjData(plant)
    joint_ids = [mujoco.mj_name2id(plant, mujoco.mjtObj.mjOBJ_JOINT, name) for name in JOINTS]
    pos, vel = plant.jnt_qposadr[joint_ids], plant.jnt_dofadr[joint_ids]
    bounds = plant.jnt_range[joint_ids]
    cfg = mm.load_config(str(profile.CANONICAL_CONFIG))
    motors = sorted(cfg.motors, key=lambda motor: motor.id)
    axis_ids = tuple(motor.id for motor in motors[:6])
    scale, gains, _, _ = profile.canonical_gravity_tuning(cfg)
    gain = scale * np.array([gains[axis] for axis in axis_ids])
    protocol_caps = np.array([36.0, 60.0, 36.0, 14.0, 14.0, 5.5])
    lower = np.maximum([motor.limits.torque_min for motor in motors[:6]], -protocol_caps)
    upper = np.minimum([motor.limits.torque_max for motor in motors[:6]], protocol_caps)

    radius = np.array([0.45, 0.27, 0.25, 0.35, 0.30, 0.30])
    rng = np.random.default_rng(seed)
    targets = np.vstack([START, START + rng.uniform(-radius, radius, size=(3, len(JOINTS)))])
    assert np.all((targets > bounds[:, 0]) & (targets < bounds[:, 1]))
    ticks_per_segment, steps_per_tick = 45, 10
    segment_seconds = ticks_per_segment * steps_per_tick * plant.opt.timestep
    rms = {}
    for compensate in (False, True):
        mujoco.mj_resetData(plant, data)
        data.qpos[pos] = START
        rig = _core.build_fake_rig(motors)
        assert rig.manager.open()
        gravity = _motion_gravity.MotionGravity(
            rig.manager, cfg, urdf, on_fault=lambda: pytest.fail('unexpected motion gravity fault'),
            logger=logging.getLogger(__name__))
        # Advance the actual ramp on simulation time without sleeping.
        gravity._clock = lambda: data.time
        try:
            torque = np.zeros(len(JOINTS))
            receive_pose(rig, data.qpos[pos], data.qvel[vel], torque, 0)
            if compensate:
                with pytest.raises(ValueError, match='gripper'):
                    gravity.configure((7,), True)
                gravity.configure(axis_ids, True)
                gravity._clock = lambda: data.time + _motion_gravity.RAMP_S
                commands = [_core.MotorCommand(id=axis) for axis in axis_ids]
                commands[2].torque_feedforward = 100.0
                commands[5].torque_feedforward = -100.0
                limited = gravity(Mode.MIT, commands)
                assert limited[2].torque_feedforward == upper[2] == 30.0
                assert limited[5].torque_feedforward == lower[5] == -5.5

            errors = []
            sample = 0
            for start, end in zip(targets[:-1], targets[1:]):
                for tick in range(1, ticks_per_segment + 1):
                    sample += 1
                    states = receive_pose(rig, data.qpos[pos], data.qvel[vel], torque, sample)
                    measured = np.array([state.position for state in states[:6]])
                    speed = np.array([state.velocity for state in states[:6]])
                    np.testing.assert_allclose(measured, data.qpos[pos], atol=0.0002, rtol=0)
                    np.testing.assert_allclose(speed, data.qvel[vel], atol=0.0008, rtol=0)
                    np.testing.assert_allclose([state.torque for state in states[:6]], torque,
                                               atol=0.001, rtol=0)

                    phase = tick / ticks_per_segment
                    fraction = phase ** 3 * (10 - 15 * phase + 6 * phase ** 2)
                    target = start + (end - start) * fraction
                    target_speed = (end - start) * 30 * phase ** 2 * (1 - phase) ** 2 / segment_seconds
                    commands = [_core.MotorCommand(id=axis, position=p, velocity=v, kp=75.0, kd=8.0)
                                for axis, p, v in zip(axis_ids, target, target_speed)]
                    commands.append(_core.MotorCommand(id=7, position=0.3, torque_feedforward=0.2))
                    projected = gravity(Mode.MIT, commands)
                    feedforward = np.array([command.torque_feedforward for command in projected[:6]])
                    assert projected[6].torque_feedforward == pytest.approx(0.2)
                    expected = np.zeros(len(JOINTS))
                    if compensate:
                        reference.qpos[pos] = measured
                        mujoco.mj_forward(plant, reference)
                        expected = np.clip(gain * reference.qfrc_bias[vel], lower, upper)
                    np.testing.assert_allclose(feedforward, expected, atol=1e-8, rtol=0)

                    torque = np.clip([command.kp * (command.position - p)
                                      + command.kd * (command.velocity - v) + ff
                                      for command, p, v, ff in zip(projected, measured, speed, feedforward)],
                                     lower, upper)
                    data.qfrc_applied[vel] = torque
                    for _ in range(steps_per_tick):
                        mujoco.mj_step(plant, data)
                    assert np.all((data.qpos[pos] > bounds[:, 0]) & (data.qpos[pos] < bounds[:, 1]))
                    errors.append(data.qpos[pos] - target)
            assert data.time == pytest.approx((len(targets) - 1) * segment_seconds)
            rms[compensate] = float(np.sqrt(np.mean(np.square(errors))))
        finally:
            rig.manager.close()

    record_property('seed', seed)
    record_property('mujoco', mujoco.__version__)
    record_property('tracking_rmse_without_gravity_rad', rms[False])
    record_property('tracking_rmse_with_gravity_rad', rms[True])
    assert rms[True] < 0.8 * rms[False]
