r"""Learning demo: how does the AI pick a function? It reads OUR descriptions.
Not part of the app: a small script I wrote while learning how tool calling works.
Needs Ollama running locally with qwen2.5:7b (ollama pull qwen2.5:7b).
Run:  .venv\Scripts\python learning\how_ai_picks.py
"""
import ollama


def make_tool(name, description):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object",
                       "properties": {"employee_name": {"type": "string"}},
                       "required": ["employee_name"]}}}


def ask(sentence, tools):
    reply = ollama.chat(model="qwen2.5:7b", messages=[{"role": "user", "content": sentence}],
                        tools=tools, options={"temperature": 0})
    calls = reply.message.tool_calls
    return calls[0].function.name if calls else "(no function)"


correct_tools = [
    make_tool("assign_course", "Assign a training course to an employee"),
    make_tool("show_overdue", "Show courses an employee has not finished before the due date"),
    make_tool("add_employee", "Create a new employee record for someone joining the company"),
]

sentences = [
    "give Arjun the SQL training",
    "which courses is Arjun late on?",
    "Raj is joining us next week as a developer",
]

print("\nEXPERIMENT 1: good descriptions\n" + "-" * 40)
for s in sentences:
    print(f'"{s}"\n   -> AI picked: {ask(s, correct_tools)}\n')

# Now we SWAP two descriptions on purpose (names stay the same).
wrong_tools = [
    make_tool("assign_course", "Show courses an employee has not finished before the due date"),
    make_tool("show_overdue", "Assign a training course to an employee"),
    make_tool("add_employee", "Create a new employee record for someone joining the company"),
]
print("EXPERIMENT 2: descriptions of assign_course and show_overdue SWAPPED\n" + "-" * 40)
s = sentences[0]
print(f'"{s}"\n   -> AI picked: {ask(s, wrong_tools)}\n')
