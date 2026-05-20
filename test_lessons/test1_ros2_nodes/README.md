# test1_ros2_nodes

This is the first curriculum-directed lecture fixture. It is intentionally built before any video recording:

1. define learning outcomes,
2. create a runnable ROS2 workspace,
3. run the code,
4. save logs/history,
5. use the logs and source code as evidence for diagrams, narration, and later recording.

## Learning Outcomes

- Understand what a ROS2 workspace is.
- Understand what a ROS2 package is.
- Understand what ROS2 nodes are.
- Understand how topics connect nodes.
- Understand how messages carry typed data over topics.

## Workspace

```text
ros2_ws/
  src/
    lesson_nodes_py/
```

The package contains four Python nodes:

- `counter_publisher`: publishes `std_msgs/msg/Int32`.
- `number_transformer`: subscribes to an integer topic and publishes transformed integers.
- `status_announcer`: converts transformed integers into `std_msgs/msg/String` status messages.
- `status_listener`: subscribes to string status messages and logs what it receives.

The same nodes can be reused with different topic names to demonstrate topic changes without changing the code.

## Build And Test

From this folder:

```bash
./scripts/build_workspace.sh
./scripts/run_smoke_test.sh
./scripts/run_topic_change_demo.sh
./scripts/generate_lesson_assets.sh
./scripts/validate_lesson_ready.sh
```

Generated logs go under:

```text
execution/logs/
execution/history.jsonl
```

Generated teaching assets go under:

```text
visuals/
recording/
reports/pre_recording_qa.json
```

## Recording Gate

Do not record video until these checks pass:

- workspace builds with `colcon`,
- nodes run and communicate,
- topic-change demo passes,
- logs show expected integer and string messages,
- deterministic diagrams and recording script exist,
- `reports/pre_recording_qa.json` reports `ready_for_recording: true`.

## Screen Recording

Use screen 2 (`HDMI-0`) for automated recording:

```bash
./recording/run_1min_recording_test.sh
./recording/run_full_lecture_recording.sh
```

Raw captures and recording logs are generated under:

```text
recording/raw/
recording/logs/
```

To generate narration and assemble the complete video:

```bash
./recording/generate_audio_and_complete_video.sh
```

The complete MP4 and assembly report are generated under:

```text
recording/final/
```
