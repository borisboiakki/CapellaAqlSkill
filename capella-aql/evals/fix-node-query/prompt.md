---
tags: [capella-aql]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

This query is supposed to give me the names of the node physical components but in the Interpreter it doesn't work:

aql:self.eAllContents(PhysicalComponent).select(c | c.nature = 'NODE').name

Can you fix it? (model root selected)

My model is Capella's In-Flight Entertainment System sample: /home/user/eclipse-capella/capella-7.1.1/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella
