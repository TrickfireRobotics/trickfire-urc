import rclpy
from rclpy.node import Node


class Arm(Node):
    def __init__(self) -> None:
        super().__init__("arm")


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = Arm()
    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
