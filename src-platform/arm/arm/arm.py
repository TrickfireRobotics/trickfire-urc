import rclpy
import serial
from rclpy.node import Node
from std_msgs.msg import Float32

# ---------------------------------------------------------------------------- #
#                                    Config                                    #
# ---------------------------------------------------------------------------- #

QUEUE_SIZE = 10
BAUD_RATE = 115200
COMMAND_PERIOD_SEC = 0.05

# ls -l /dev/serial/by-id/
DEFAULT_PORT = "/dev/serial/by-id/usb-Arduino__www.arduino.cc__0043_950383033313511080F1-if00"


# ---------------------------------------------------------------------------- #
#                                   ROS Node                                   #
# ---------------------------------------------------------------------------- #


class Arm(Node):
    """Drives the claw servo from a -1.0..1.0 speed command published on arm_claw"""

    def __init__(self) -> None:
        super().__init__("arm")

        self.declare_parameter("port", DEFAULT_PORT)
        port = self.get_parameter("port").value

        self._serial = serial.Serial(port, BAUD_RATE, timeout=0)
        self._read_buffer = bytearray()
        self._claw_value = 0.0

        self.create_subscription(Float32, "arm_claw", self.move_claw, QUEUE_SIZE)
        self._io_timer = self.create_timer(COMMAND_PERIOD_SEC, self._on_io_tick)

        self.get_logger().info(f"arm started, driving the claw over {port}")

    def destroy_node(self) -> None:
        if hasattr(self, "_serial") and self._serial.is_open:
            self._claw_value = 0.0
            self._send_claw_command()
            self._serial.close()
        super().destroy_node()

    # ------------------------------------------------------------------------ #
    #                                 Internals                                #
    # ------------------------------------------------------------------------ #

    def move_claw(self, msg: Float32) -> None:
        self._claw_value = max(-1.0, min(1.0, msg.data))

    def _on_io_tick(self) -> None:
        self._send_claw_command()
        self._read_replies()

    def _send_claw_command(self) -> None:
        self._serial.write(f"claw {self._claw_value:.3f}\n".encode("ascii"))

    def _read_replies(self) -> None:
        chunk = self._serial.read(256)
        if not chunk:
            return

        self._read_buffer.extend(chunk)
        while b"\n" in self._read_buffer:
            line, _, self._read_buffer = self._read_buffer.partition(b"\n")
            message = line.rstrip(b"\r").decode("ascii", errors="replace")
            self.get_logger().info(f"Uno> {message}")


# ---------------------------------------------------------------------------- #
#                                  Entrypoint                                  #
# ---------------------------------------------------------------------------- #


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = Arm()
    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
