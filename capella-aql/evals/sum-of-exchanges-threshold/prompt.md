---
tags: [capella-aql]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

For each logical component, count the outgoing functional exchanges of each of its allocated functions and add these counts up. I want an AQL query for the Interpreter (model root selected) that lists the names of the logical components whose total is greater than 5.

My model is Capella's In-Flight Entertainment System sample: /home/user/eclipse-capella/capella-7.1.1/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella
