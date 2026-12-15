"""Prepare the motion gravity projection before starting motor control."""


def prepare_motion_gravity(arm):
    from motomind_milly import milly_urdf
    from motomind_milly._motion_gravity import MotionGravity

    urdf = arm._rm.urdf_path if arm._rm is not None else milly_urdf()
    gravity = MotionGravity(arm.manager, arm._config, urdf,
                           on_fault=arm.electronic_emergency_stop, logger=arm._log)
    gravity._prepare()
    gravity._model.gravity(gravity._model.neutral())
    arm._log.info('Motion gravity model prepared before motor enable')
    return gravity
