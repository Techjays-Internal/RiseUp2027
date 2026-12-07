import { Link, Outlet } from "@tanstack/react-router";
import { HealthIndicator } from "./HealthIndicator";
import styles from "./Layout.module.css";

export function Layout() {
  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <div className={styles.inner}>
          <span className={styles.brand}>
            <span className={styles.logo} aria-hidden="true">
              C
            </span>
            Cartwheel <span className={styles.brandMuted}>Order Resolution</span>
          </span>
          <nav className={styles.nav} aria-label="Main">
            <Link to="/" className={styles.link} activeProps={{ className: `${styles.link} ${styles.active}` }}>
              Resolve an issue
            </Link>
            <Link
              to="/approvals"
              className={styles.link}
              activeProps={{ className: `${styles.link} ${styles.active}` }}
            >
              Refund approvals
            </Link>
          </nav>
          <HealthIndicator />
        </div>
      </header>
      <main className={styles.main}>
        <Outlet />
      </main>
    </div>
  );
}
