# Securing the Vibe

## Abstract
Vibe coding is everywhere, and security researchers have documented that AI coding assistants generate code with vulnerabilities, configuration errors, and even hard-coded secrets. Previous studies focused on reactive mitigation strategies that are too complex for business users. In this research, we tested whether AI agent skills based on the OWASP Top 10 for LLM Applications would measurably improve code security, as they can be implemented automatically and inexpensively without any user action. We ran 240 multi-turn sessions using three AI coding assistants, capturing application code, database changes, and chat transcripts. Generated application code was scanned using static analysis tools and reviewed for code quality. Skills reduced the security mean score per 1,000 lines of code by 83%, cut the number of applications with weaknesses from 71% to 26%, as well as eliminated hard-coded secrets and vulnerable dependencies. Furthermore, the skills did so without a measurable cost to code quality or features delivered.

## Running the Experiment

Please refer to repo section README.mds for instructions on how to run all components.