from agent_core import SchedulerAgent

agent = SchedulerAgent()

query = "Why was this schedule generated?"

response = agent.run(query)

print("\nFINAL OUTPUT:\n")
print(response)
