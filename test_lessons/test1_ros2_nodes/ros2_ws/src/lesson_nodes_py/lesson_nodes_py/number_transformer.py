from __future__ import annotations

import rclpy
from rclpy.node import Node
from std_msgs.msg import Int32


class NumberTransformer(Node):
    def __init__(self) -> None:
        super().__init__("number_transformer")
        self.declare_parameter("input_topic", "/lesson/count")
        self.declare_parameter("output_topic", "/lesson/doubled")
        self.declare_parameter("multiplier", 2)
        self.declare_parameter("offset", 0)

        self.input_topic = self.get_parameter("input_topic").value
        self.output_topic = self.get_parameter("output_topic").value
        self.multiplier = int(self.get_parameter("multiplier").value)
        self.offset = int(self.get_parameter("offset").value)

        self.publisher = self.create_publisher(Int32, self.output_topic, 10)
        self.subscription = self.create_subscription(Int32, self.input_topic, self.handle_number, 10)
        self.get_logger().info(
            f"number_transformer subscribing Int32 on {self.input_topic}, "
            f"publishing Int32 on {self.output_topic}, multiplier={self.multiplier}, offset={self.offset}"
        )

    def handle_number(self, message: Int32) -> None:
        transformed = Int32()
        transformed.data = message.data * self.multiplier + self.offset
        self.publisher.publish(transformed)
        self.get_logger().info(
            f"received {message.data} from {self.input_topic}; "
            f"published transformed={transformed.data} on {self.output_topic}"
        )


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = NumberTransformer()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()

