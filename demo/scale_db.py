r"""Build a separate 150-employee demo database for the "show all employees" demo.

The normal demo data (data/training.db, 9 employees) is never touched. This writes
data/demo_150.db (git-ignored): the usual seed plus "Test Person 010" ... "Test Person 150"
(synthetic data only), then prints the command that starts the app on it.

Run (Windows, from the project folder; free, no API calls):
  .venv\Scripts\python -m demo.scale_db
"""
from app.config import ROOT_DIR
from app.db.models import Base, Employee
from app.db.seed import DEMO_PASSWORD, seed
from app.db.session import make_engine, session_scope
from app.db.synthetic import add_synthetic_employees
from sqlalchemy.orm import sessionmaker

DB_PATH = ROOT_DIR / "data" / "demo_150.db"


def build(total: int = 150) -> str:
    url = f"sqlite:///{DB_PATH.as_posix()}"
    engine = make_engine(url)
    Base.metadata.drop_all(engine)       # always rebuilt from scratch, so reruns give the same data
    Base.metadata.create_all(engine)
    with session_scope(sessionmaker(bind=engine, expire_on_commit=False)) as s:
        seed(s)
        add_synthetic_employees(s, total)
        count = s.query(Employee).count()
    engine.dispose()
    assert count == total, f"expected {total} employees, got {count}"
    return url


if __name__ == "__main__":
    url = build()
    print(f"Built {DB_PATH} with 150 employees. Demo password for all users: {DEMO_PASSWORD}")
    print("Start the app on it (PowerShell):")
    print(f'  $env:DATABASE_URL="{url}"; .venv\\Scripts\\python -m streamlit run app/ui/main.py')
    print("Then log in as hr.admin and ask \"Show all employees\". Close the terminal to go back to the normal data.")
