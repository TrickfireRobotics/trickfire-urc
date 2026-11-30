import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32


class MissionControl(Node):
    ARM_TOPICS = (
        "arm_shoulder_up_down",
        "arm_elbow_up_down",
        "arm_baseplate_left_right",
        "arm_gripper_up_down",
        "arm_gripper_left_right",
        "arm_claw_open",
        "arm_claw_close",
    )

    def __init__(self) -> None:
        super().__init__("mission_control")
        self.arm_subscriptions = {
            topic: self.create_subscription(Float32, topic, self._make_arm_callback(topic), 10)
            for topic in self.ARM_TOPICS
        }

    def _make_arm_callback(self, topic: str):
        def callback(msg: Float32) -> None:
            self.arm_on(topic, msg.data)

        return callback

    def arm_on(self, topic: str, value: float) -> None:
        self.get_logger().info(f"[{topic}] {value}")


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = MissionControl()
    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
