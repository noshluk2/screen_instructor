from __future__ import annotations

import rclpy
from rclpy.node import Node
from std_msgs.msg import Int32


class CounterPublisher(Node):
    def __init__(self) -> None:
        super().__init__("counter_publisher")
        self.declare_parameter("output_topic", "/lesson/count")
        self.declare_parameter("start", 1)
        self.declare_parameter("step", 1)
        self.declare_parameter("max_count", 5)
        self.declare_parameter("period_sec", 0.25)

        self.output_topic = self.get_parameter("output_topic").value
        self.current = int(self.get_parameter("start").value)
        self.step = int(self.get_parameter("step").value)
        self.max_count = int(self.get_parameter("max_count").value)
        period_sec = float(self.get_parameter("period_sec").value)

        self.publisher = self.create_publisher(Int32, self.output_topic, 10)
        self.timer = self.create_timer(period_sec, self.publish_count)
        self.sent = 0
        self.get_logger().info(
            f"counter_publisher publishing Int32 on {self.output_topic}, "
            f"start={self.current}, step={self.step}, max_count={self.max_count}"
        )

    def publish_count(self) -> None:
        message = Int32()
        message.data = self.current
        self.publisher.publish(message)
        self.sent += 1
        self.get_logger().info(f"published count={message.data} topic={self.output_topic}")
        self.current += self.step
        if self.sent >= self.max_count:
            self.get_logger().info("counter_publisher completed planned message count")
            self.destroy_timer(self.timer)
            rclpy.shutdown()


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = CounterPublisher()
    try:
        rclpy.spin(node)
    finally:
        if rclpy.ok():
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()

