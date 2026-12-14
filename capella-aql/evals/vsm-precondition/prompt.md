---
tags: [capella-aql]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I'm extending Capella with a viewpoint (.odesign). In my diagram description, a node mapping takes logical components as semantic candidates. Write the Precondition Expression of that mapping: show the candidate only if it is not an actor, has at least one allocated function and owns at least one component port.

My model is Capella's In-Flight Entertainment System sample: /home/user/eclipse-capella/capella-7.1.1/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella
