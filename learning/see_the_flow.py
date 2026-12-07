r"""Tiny learning demo: shows every step of an AI agent's tool flow.
Not part of the app: a small script I wrote while learning how tool calling works.
Needs Ollama running locally with qwen2.5:7b (ollama pull qwen2.5:7b).
Run:  .venv\Scripts\python learning\see_the_flow.py
"""
import json
import ollama

# ---------- OUR CODE: a normal Python function + a tiny fake "database" ----------
fake_database = {"Arjun": []}

def assign_course(employee_name, course_name):
    fake_database[employee_name].append(course_name)
    return f"Saved! {employee_name} now has courses: {fake_database[employee_name]}"


# ---------- The description of our function that we send to the AI ----------
tools_list = [{
    "type": "function",
    "function": {
        "name": "assign_course",
        "description": "Assign a training course to an employee",
        "parameters": {
            "type": "object",
            "properties": {
                "employee_name": {"type": "string"},
                "course_name": {"type": "string"},
            },
            "required": ["employee_name", "course_name"],
        },
    },
}]


def line(title):
    print("\n" + "=" * 60 + f"\n{title}\n" + "=" * 60)


user_text = "Please assign the SQL course to Arjun"
line("STEP 1  USER typed")
print(user_text)

line("STEP 2  OUR CODE sends the AI: the user's text + the list of our functions")
messages = [{"role": "user", "content": user_text}]
print("messages:", messages)
print("functions the AI may ask for:", [t["function"]["name"] for t in tools_list])
reply = ollama.chat(model="qwen2.5:7b", messages=messages, tools=tools_list)

line("STEP 3  AI replies to OUR CODE (not to the user): 'please run this function'")
call = reply.message.tool_calls[0]
print("function name :", call.function.name)
print("values        :", json.dumps(call.function.arguments))

line("STEP 4  OUR CODE runs the real Python function")
result = assign_course(**call.function.arguments)
print(result)

line("STEP 5  OUR CODE sends the result back to the AI")
messages.append(reply.message)
messages.append({"role": "tool", "content": result})
final = ollama.chat(model="qwen2.5:7b", messages=messages)

line("STEP 6  AI writes the final reply -> this is what the USER sees")
print(final.message.content)
