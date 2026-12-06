from enum import Enum, auto

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from std_msgs.msg import String


class ArmState(Enum):
    IDLE = auto()
    WAITING = auto()
    READY = auto()
    ERROR = auto()
    CHARACTER_COMPLETE = auto()
    COMPLETE = auto()


class StringProcessingNode(Node):
    def __init__(self) -> None:
        super().__init__("string_processing_node")

        # Node parameters
        self.declare_parameter("message_topic", "/typing/message")
        self.declare_parameter("character_topic", "/typing/character")

        message_topic = self.get_parameter("message_topic").value
        character_topic = self.get_parameter("character_topic").value

        self.message = ""
        self.character_index = 0
        self.arm_state = ArmState.IDLE

        # Subscribers
        self.message_subscription = self.create_subscription(
            String, message_topic, self.message_callback, 10
        )

        # Publishers
        self.character_publisher = self.create_publisher(String, character_topic, 10)

        self.get_logger().info("String processing node started")

    # Callbacks
    def message_callback(self, msg: String):
        # Store a new original typing string
        self.message = msg.data
        self.character_index = 0
        self.get_logger().info(f"Received typing message: {self.message!r}")

    # Main logic
    def set_arm_state(self, new_state: ArmState):
        # Updata the arm state
        previous_state = self.arm_state

        if new_state == ArmState.ERROR:
            # Restart the string from its first character
            # Do not modify the original message
            self.character_index = 0
            self.arm_state = ArmState.ERROR
            self.get_logger().warning("Arm returned ERROR. Restarting from the first character")
            return

        if new_state == ArmState.CHARACTER_COMPLETE:
            if previous_state == ArmState.WAITING:
                self.character_index += 1

                if self.character_index >= len(self.message):
                    self.arm_state = ArmState.COMPLETE
                    self.get_logger().info("Typing mission complete")
                    return

            self.arm_state = ArmState.CHARACTER_COMPLETE
            return

        if new_state == ArmState.READY:
            self.arm_state = ArmState.READY

            # Publish only when the arm state changes to READY
            if previous_state != ArmState.READY:
                self.publish_current_character()

        self.arm_state = new_state

    def publish_current_character(self):
        if not self.message:
            self.get_logger().warning("No typing message")
            return

        if self.character_index >= len(self.message):
            self.arm_state = ArmState.COMPLETE
            self.get_logger().info("Typing mission complete")
            return

        character = self.message[self.character_index]

        # Publish the current character without updating the current index
        msg = String()
        msg.data = character
        self.character_publisher.publish(msg)

        self.get_logger().info(f"Published character {self.character_index + 1}: {character!r}")


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    string_processing_node = None
    try:
        string_processing_node = StringProcessingNode()
        rclpy.spin(string_processing_node)

    except KeyboardInterrupt:
        pass
    except ExternalShutdownException:
        if string_processing_node is not None:
            string_processing_node.get_logger().info("Shutting down string_processing_node")
    finally:
        if string_processing_node is not None:
            string_processing_node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
