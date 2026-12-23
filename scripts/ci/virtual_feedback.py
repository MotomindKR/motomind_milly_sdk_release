"""Synthetic Milly motor reports for tests. No bus or device access."""
import struct

from motomind_milly import _core


# Full-scale encoder ranges by axis, independent of the user command limits.
VELOCITY = (50, 20, 50, 33, 33, 50, 50)
TORQUE = (36, 60, 36, 14, 14, 5.5, 5.5)


def _encode(value, limit):
    if not -limit <= value <= limit:
        raise ValueError(f'Feedback {value} outside ±{limit}')
    return round((value / limit + 1) * 65535 / 2)


def feedback_frame(axis, position, velocity, torque, temperature, *, fault_bits=0):
    """Encode a normal 8-byte status frame for the canonical host and axis directions."""
    if axis not in range(1, 8) or not 0 <= fault_bits <= 63:
        raise ValueError('Invalid axis or fault field')
    frame = _core.CanFrame()
    frame.id = (2 << 24) | (2 << 22) | (fault_bits << 16) | (axis << 8)
    frame.dlc = 8
    frame.data = list(struct.pack('>4H', _encode(position, 12.57),
                                  _encode(velocity, VELOCITY[axis - 1]),
                                  _encode(torque, TORQUE[axis - 1]), round(temperature * 10)))
    return frame


def check_motor_feedback(manager, send):
    """Drive the native RX thread and distinguish fresh reports from cached values."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    def sample(axes, offset, fault_axis=None):
        expected = {i: ((-1 if i in (2, 3) else 1) * (0.01 * i + offset),
                        -0.02 * i, 0.1 * i, 25.0 + i) for i in axes}
        frames = [feedback_frame(i, *values, fault_bits=int(i == fault_axis))
                  for i, values in expected.items()]
        done = Event()

        def report():
            while not done.wait(0.01):
                for frame in frames:
                    send(frame)

        with ThreadPoolExecutor(max_workers=1) as executor:
            task = executor.submit(report)
            try:
                reports = manager.wait_fresh_feedback(250)
            finally:
                done.set()
            task.result(timeout=1)
        assert set(reports) == set(axes), (sorted(reports), list(axes))
        for i, report in reports.items():
            assert report.motor_id == i and report.mode_status == 2
            assert report.fault_bits == int(i == fault_axis)
            values = (report.position, report.velocity, report.torque, report.temperature)
            for got, want, tol in zip(values, expected[i], (0.0002, 0.0008, 0.001, 0.05)):
                assert abs(got - want) <= tol, (i, values, expected[i])

    sample(range(1, 8), 0.0)
    sample(range(1, 7), 0.05, fault_axis=4)
    sample(range(1, 8), 0.1)
