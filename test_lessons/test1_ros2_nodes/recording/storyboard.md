# Recording Storyboard

## scene_001_intro: What we are building

- Visual: `visuals/workspace_package_layout.png`
- Screen action: Show the lesson folder, curriculum file, and workspace layout diagram.
- Narration goal: State the five learning outcomes: workspace, package, nodes, topics, and messages.
- Evidence:
  - Build and run a small ROS2 Python package where nodes communicate through topics using typed messages.

## scene_002_workspace_package: Workspace and package structure

- Visual: `visuals/workspace_package_layout.png`
- Screen action: Open ros2_ws/src/lesson_nodes_py, package.xml, and setup.py.
- Narration goal: Explain that the workspace contains packages, and the package exposes Python node executables.
- Evidence:
  - ros2_ws/src
  - package.xml
  - setup.py

## scene_003_build: Build with colcon

- Visual: `visuals/workspace_package_layout.png`
- Screen action: Run ./scripts/build_workspace.sh or show the saved build.log.
- Narration goal: Connect colcon build to build/install/log outputs and the install setup file.
- Evidence:
  - Summary: 1 package finished [1.22s]

## scene_004_node_flow: Nodes, topics, and message types

- Visual: `visuals/node_topic_message_flow.png`
- Screen action: Show the four node files and the node-topic-message flow diagram.
- Narration goal: Explain that nodes communicate through topic names and typed messages, not direct function calls.
- Evidence:
  - /lesson/count
  - /lesson/doubled
  - /lesson/status
  - std_msgs/msg/Int32
  - std_msgs/msg/String

## scene_005_run_default: Run the default topic pipeline

- Visual: `visuals/node_topic_message_flow.png`
- Screen action: Run ./scripts/run_smoke_test.sh, then open the default logs.
- Narration goal: Show count values being published, transformed, converted to status text, and received.
- Evidence:
  - [INFO] [1779256241.109751178] [status_listener]: heard status #1 on /lesson/status: doubled value: 2

## scene_006_change_topics: Change topics without changing code

- Visual: `visuals/topic_change_same_nodes.png`
- Screen action: Run ./scripts/run_topic_change_demo.sh and compare the changed topic names.
- Narration goal: Explain that the same executables work because topic names are runtime parameters.
- Evidence:
  - [INFO] [1779256287.643281732] [status_listener]: heard status #1 on /lesson/temperature_status: scaled temperature: 40

## scene_007_wrap: Lesson recap

- Visual: `visuals/topic_change_same_nodes.png`
- Screen action: Show execution/history.jsonl and summarize the successful checks.
- Narration goal: Reinforce the five learning outcomes and mention that the fixture is ready for recording.
- Evidence:
  - build_workspace:passed
  - run_smoke_test:passed
  - run_topic_change_demo:passed
