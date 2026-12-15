"""Cross-check the wheel-installed Milly model with headless MuJoCo."""
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco
import numpy as np
import pytest
import yaml

import motomind_milly as mm
from motomind_milly import profile
from motomind_robot_model import RobotModel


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
