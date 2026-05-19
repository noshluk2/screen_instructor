# Golden Cases

Drop JSON expectation files here for curated regression videos.

Each file should follow this shape:

```json
{
  "video_id": "golden_astar_01",
  "expected_events": [
    "opened planner file",
    "added heuristic function",
    "ran build command",
    "opened RViz",
    "path became visible"
  ],
  "expected_screen_types": [
    "code_editor",
    "terminal",
    "rviz"
  ],
  "important_timestamps": [12.2, 44.8, 71.4]
}
```
