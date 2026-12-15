#!/usr/bin/env python3
"""MIT warm-start demo: move all six arm joints to zero, then wait for Ctrl-C.

The target is the explicit zero posture ``[0, 0, 0, 0, 0, 0]``. Because
``move_mit`` updates one motor at a time, this example updates all six arm
motors at 30 Hz along one 3-second cosine ramp. The gripper is included and
also moves to 0 rad (closed). Ctrl-C normally ramps damping to zero over
10 seconds before closing CAN. Support or park the arm throughout shutdown.

  python3 examples/python/move_mit_test.py --product-id MILLY_ABCD  # Linux / macOS
  python examples/python/move_mit_test.py --product-id MILLY_ABCD  # Windows
"""

from __future__ import annotations

import argparse
import math
import time
import signal

import motomind_milly as mm

from _motion_warmup import prepare_motion_gravity

WARMUP_SECONDS = 3.0
COMMAND_RATE_HZ = 30.0


def _parse_bool(value: str) -> bool:
    normalized = value.lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise argparse.ArgumentTypeError("must be true or false")


def _motors(arm: mm.Arm):
    if arm._config is None:
        raise RuntimeError("move_mit_test needs the create_arm product path")
    motors = list(arm._config.motors)
    if len(motors) != 7:
        raise RuntimeError(f"expected six arm motors plus gripper, found {[motor.id for motor in motors]}")
    return motors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="MIT warm-start to [0, 0, 0, 0, 0, 0], then shutdown")
    parser.add_argument("--product-id", required=True,
                        help="robot ID engraved on the arm")
    parser.add_argument("--gui", type=_parse_bool, default=True,
                        metavar="{true,false}",
                        help="open the motor-state monitor (default: true)")
    parser.add_argument("--gravity-compensation", action="store_true", default=False,
                        help="enable arm-joint gravity compensation; gripper stays OFF (default: OFF)")
    args = parser.parse_args()
    arm = mm.create_arm(args.product_id)
    window = None
    enable_attempted = False
    try:
        if args.gui:
            from motomind_milly._position_gui_process import PositionProcessMonitor, motor_feedback_snapshot
            # Tk stays in its own process, as in ROS2; no control buttons or CAN queries.
            window = PositionProcessMonitor(
                arm.manager, arm._config, poll_ms=100,
                title=f"{args.product_id} — motor feedback",
                feedback_snapshot=lambda: motor_feedback_snapshot(arm.manager, 0.5),
            )
            window.start(wait=True)
        gravity = prepare_motion_gravity(arm) if args.gravity_compensation else None
        enable_attempted = True
        if not arm.enable().ok:
            print("! enable failed")
            return 1
        if gravity is not None:
            arm._supervisor.install_motion_gravity(gravity)
        motors = _motors(arm)

        print("MIT target: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0] rad (joint_1 -> joint_6)")
        print("gripper target: 0.0 rad (closed)")
        print("warm start: current posture -> zero over 3.0 s")
        input("Enter to start; keep clear of the arm... ")

        if gravity is not None:
            # HOLD keeps streaming while the manager waits for the next feedback cycle.
            fresh = arm.manager.wait_fresh_feedback(timeout_ms=100)
            if any(motor.id not in fresh for motor in motors):
                print("! incomplete live feedback after enable; refusing to start gravity compensation")
                return 1
        states = {state.id: state for state in arm.states()}
        missing = [motor.id for motor in motors if motor.id not in states]
        if missing:
            print(f"! no feedback from motor(s) {missing}; refusing to move")
            return 1
        start = {motor.id: states[motor.id].position for motor in motors}

        start_time = time.monotonic()
        period = 1.0 / COMMAND_RATE_HZ
        while True:
            elapsed = min(time.monotonic() - start_time, WARMUP_SECONDS)
            phase = math.pi * elapsed / WARMUP_SECONDS
            alpha = 0.5 * (1.0 - math.cos(phase))
            alpha_dot = 0.5 * math.pi * math.sin(phase) / WARMUP_SECONDS
            for motor in motors:
                initial = start[motor.id]
                arm.move_mit(
                    motor.id,
                    position=(1.0 - alpha) * initial,
                    velocity=-alpha_dot * initial,
                    torque_feedforward=0.0,
                    gravity_compensation=(args.gravity_compensation and motor.joint_name != 'gripper'),
                )
            if elapsed >= WARMUP_SECONDS:
                break
            time.sleep(period)

        print("zero posture reached. Press Ctrl-C to stop safely.")
        while True:
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\n[interrupt] stopping safely", flush=True)
        return 0
    finally:
        # Repeated Ctrl+C must not interrupt shutdown or leave the GUI child behind.
        previous_sigint = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            if enable_attempted:
                result = arm.shutdown()  # canonical exit reaction; never disable()
                if not result.ok:
                    raise RuntimeError(f"SDK shutdown failed: {result.message}")
                print("[stop] SDK shutdown completed", flush=True)
            else:
                arm.disconnect()  # GUI/model initialization failed before enable
        finally:
            try:
                if window is not None:
                    window.close(wait=True)
            finally:
                signal.signal(signal.SIGINT, previous_sigint)


if __name__ == "__main__":
    raise SystemExit(main())
