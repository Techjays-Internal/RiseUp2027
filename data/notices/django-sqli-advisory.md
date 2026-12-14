From: Django Security Team <security@djangoproject.example>
Subject: CVE-2027-0142: SQL injection in QuerySet.values() with JSONField keys (Django below 5.1.4)

Severity: High

Summary: Crafted JSONField key names passed to QuerySet.values() or values_list() can inject SQL
on some database backends.

Who is affected: every project running Django 5.1.x below 5.1.4, 5.0.x below 5.0.11 or 4.2.x below
4.2.18. Flask, FastAPI and other frameworks are not affected.

Fix: upgrade to Django 5.1.4, 5.0.11 or 4.2.18. Deadline under our security policy: 15 March 2027.

- Django Security Team
