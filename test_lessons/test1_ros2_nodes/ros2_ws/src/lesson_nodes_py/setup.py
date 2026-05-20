from setuptools import find_packages, setup

package_name = "lesson_nodes_py"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Luqman",
    maintainer_email="luqman@example.com",
    description="Beginner ROS2 Python nodes for topic and message lessons.",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "counter_publisher = lesson_nodes_py.counter_publisher:main",
            "number_transformer = lesson_nodes_py.number_transformer:main",
            "status_announcer = lesson_nodes_py.status_announcer:main",
            "status_listener = lesson_nodes_py.status_listener:main",
        ],
    },
)

