"""Build the analyst crew and run it."""

from crewai import Agent, Crew, Task

from newsdesk.tools import save_summary, scrape_site


def run_crew(url: str) -> str:
    analyst = Agent(
        role="News analyst",
        goal="Summarise web pages accurately",
        backstory="You read pages carefully and write short summaries.",
        tools=[scrape_site, save_summary],
    )
    task = Task(
        description=f"Scrape {url}, summarise it in three sentences, and save it as summary.txt.",
        expected_output="Confirmation that the summary was saved.",
        agent=analyst,
    )
    crew = Crew(agents=[analyst], tasks=[task])
    result = crew.kickoff()
    return str(result)


if __name__ == "__main__":
    print(run_crew("https://example.com"))
