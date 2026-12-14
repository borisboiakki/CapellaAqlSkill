---
tags: [capella-aql]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I'm writing an M2Doc template for Capella. The template variable self is the model root (the SystemEngineering element). I need one expression that prints the names of the logical actors in alphabetical order, separated by commas, as a single line of text.

My model is Capella's In-Flight Entertainment System sample: /home/user/eclipse-capella/capella-7.1.1/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella
