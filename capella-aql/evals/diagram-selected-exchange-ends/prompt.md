---
tags: [capella-aql]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

In a Logical Data Flow Blank diagram I selected the functional exchange edge "Media Files" and opened the Interpreter view. I want an AQL query that gives the source function and the target function of that exchange as one text: "<source function> -> <target function>".

My model is Capella's In-Flight Entertainment System sample: /home/user/eclipse-capella/capella-7.1.1/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella
