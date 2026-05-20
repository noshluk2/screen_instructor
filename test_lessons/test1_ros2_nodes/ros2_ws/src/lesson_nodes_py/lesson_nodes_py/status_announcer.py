from __future__ import annotations

import rclpy
from rclpy.node import Node
from std_msgs.msg import Int32, String


class StatusAnnouncer(Node):
    def __init__(self) -> None:
        super().__init__("status_announcer")
        self.declare_parameter("input_topic", "/lesson/doubled")
        self.declare_parameter("output_topic", "/lesson/status")
        self.declare_parameter("label", "doubled value")

        self.input_topic = self.get_parameter("input_topic").value
        self.output_topic = self.get_parameter("output_topic").value
        self.label = self.get_parameter("label").value

        self.publisher = self.create_publisher(String, self.output_topic, 10)
        self.subscription = self.create_subscription(Int32, self.input_topic, self.handle_number, 10)
        self.get_logger().info(
            f"status_announcer subscribing Int32 on {self.input_topic}, "
            f"publishing String on {self.output_topic}, label={self.label}"
        )

    def handle_number(self, message: Int32) -> None:
        status = String()
        status.data = f"{self.label}: {message.data}"
        self.publisher.publish(status)
        self.get_logger().info(
            f"received transformed={message.data} from {self.input_topic}; "
            f"published status='{status.data}' on {self.output_topic}"
        )


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = StatusAnnouncer()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()

