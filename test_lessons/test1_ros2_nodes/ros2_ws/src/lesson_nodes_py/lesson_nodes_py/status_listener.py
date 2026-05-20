from __future__ import annotations

import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class StatusListener(Node):
    def __init__(self) -> None:
        super().__init__("status_listener")
        self.declare_parameter("input_topic", "/lesson/status")
        self.input_topic = self.get_parameter("input_topic").value
        self.subscription = self.create_subscription(String, self.input_topic, self.handle_status, 10)
        self.received_count = 0
        self.get_logger().info(f"status_listener subscribing String on {self.input_topic}")

    def handle_status(self, message: String) -> None:
        self.received_count += 1
        self.get_logger().info(f"heard status #{self.received_count} on {self.input_topic}: {message.data}")


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = StatusListener()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()

