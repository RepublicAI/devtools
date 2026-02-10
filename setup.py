from setuptools import setup, find_packages

setup(
    name="republic-devtools",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "requests>=2.28.0",
        "click>=8.0.0",
        "ecdsa>=0.18.0",
        "bech32>=1.2.0",
        "pycryptodome>=3.15.0",
    ],
    entry_points={
        "console_scripts": [
            "republic-dev=republic_devtools.cli:main",
        ],
    },
    python_requires=">=3.8",
)
