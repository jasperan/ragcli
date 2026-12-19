from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="oracle-ragcli",
    version="2.0.1",
    author="jasperan",
    author_email="dev@example.com",
    description="Production RAG system with multi-agent reasoning, knowledge graph, and hybrid search for Oracle DB 26ai",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/jasperan/ragcli",
    packages=find_packages(),
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: GNU General Public License v3 (GPLv3)",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.12",
    install_requires=[
        "typer>=0.9.0",
        "click>=8.1.0",
        "rich>=13.7.0",
        "questionary>=2.0.0",
        "oracledb>=1.4.0",
        "pyyaml>=6.0.1",
        "requests>=2.31.0",
        "plotly>=5.17.0",
        "langchain-oracledb>=0.1.0",
        "tiktoken>=0.7.0",
        "numpy>=1.26.0",
        "umap-learn>=0.5.0",
        "scikit-learn>=1.4.0",
        "psutil>=5.9.0",
        "pdfplumber>=0.10.3",
        "fastapi>=0.104.0",
        "uvicorn[standard]>=0.24.0",
        "python-multipart>=0.0.9",
        "pydantic>=2.0.0",
        "watchdog>=3.0.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "black>=23.0.0",
            "isort>=5.12.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "ragcli=ragcli.cli.main:main",
        ],
    },
)
