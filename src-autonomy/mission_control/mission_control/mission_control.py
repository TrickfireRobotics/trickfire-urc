import rclpy
from rclpy.node import Node


class MissionControl(Node):
    def __init__(self) -> None:
        super().__init__("mission_control")


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = MissionControl()
    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
