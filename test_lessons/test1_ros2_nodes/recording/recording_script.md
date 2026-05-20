# Recording Script: ROS2 Workspaces, Packages, Nodes, Topics, and Messages

## Scene 1: What we are building

Today we are going to build a small ROS2 Python workspace from scratch. By the end, you should be able to point to the workspace, identify the package, run multiple nodes, explain how topics connect those nodes, and recognize the message types moving through the system.

Show `curriculum/learning_outcomes.json`, then show `visuals/workspace_package_layout.png`.

## Scene 2: Workspace and package

This folder is our ROS2 workspace. The important convention is `ros2_ws/src`: source packages live inside `src`, and build outputs are generated later. Inside `src`, we have one package named `lesson_nodes_py`.

Open `package.xml` and `setup.py`. The metadata tells ROS2 what this package is, and the console entry points tell ROS2 which Python functions can be launched as nodes.

## Scene 3: Build the workspace

Run:

```bash
./scripts/build_workspace.sh
```

After the build, point at `build/`, `install/`, and `log/`. The `install/setup.bash` file is what makes the package available to `ros2 run`.

## Scene 4: Nodes, topics, and messages

Show `visuals/node_topic_message_flow.png`.

We have four nodes. `counter_publisher` publishes integer count messages. `number_transformer` subscribes to those integers and publishes transformed integers. `status_announcer` converts the transformed integer into status text. `status_listener` receives that text.

The key idea is that these nodes do not call each other directly. They communicate through topics, and the topic has a message type. Here the numeric topics use `std_msgs/msg/Int32`, and the status topic uses `std_msgs/msg/String`.

## Scene 5: Run the default topic flow

Run:

```bash
./scripts/run_smoke_test.sh
```

Then open the default logs. Show that `/lesson/count` reaches 20, `/lesson/doubled` reaches 40, and `/lesson/status` receives `doubled value: 40`.

## Scene 6: Change topics without changing node code

Show `visuals/topic_change_same_nodes.png`.

Now we run the same executables with different topic parameters:

```bash
./scripts/run_topic_change_demo.sh
```

The topic names change to `/lesson/raw_temperature`, `/lesson/temperature_scaled`, and `/lesson/temperature_status`. Show that the transformed value reaches 200. The node code stays reusable because the topic names are parameters.

## Scene 7: Recap

Show `execution/history.jsonl`.

We built the workspace, ran the default topic pipeline, then ran the same node code with changed topic names. That covers the lesson outcomes: workspace, package, nodes, topics, and messages.
