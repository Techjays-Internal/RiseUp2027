# Spring MVC vs Spring Boot

**Short answer:** They are not alternatives. Spring MVC is a web framework, part of the Spring Framework, that uses the controller pattern for web apps and REST APIs. Spring Boot is a layer on top of Spring that auto-configures and packages applications, and it commonly uses Spring MVC for its web layer. Most of this comes from my background knowledge. Only the auto-configuration points are backed by pages I read [1], plus a search snippet from the Boot docs.

**Spring MVC**
- It provides the web layer: DispatcherServlet, @Controller/@RestController, request mapping, view resolution and so on.
- In a plain Spring MVC project you configure it yourself. That means setting up the DispatcherServlet, view resolvers and component scanning with XML or Java config, then building a WAR and deploying it to an external servlet container such as Tomcat. (Background knowledge, not verified in the sources I fetched.)

**Spring Boot**
- It auto-configures your Spring application based on the jars on your classpath. For example, if HSQLDB is present and you haven't defined a database connection, it sets up an in-memory database [1].
- You opt in with @SpringBootApplication or @EnableAutoConfiguration [1].
- Auto-configuration is non-invasive. If you define your own beans, such as a DataSource, the defaults back away. You can also exclude specific auto-configurations, and the `--debug` switch shows which ones were applied [1].
- According to the Boot docs, spring-boot-starter-web adds Tomcat and Spring MVC. Boot's auto-configuration then assumes a web application and sets Spring up accordingly (search snippet from the Boot reference; I did not open that page).
- Other typical features, from my background knowledge and not verified in the sources I fetched: starter dependencies, an embedded server so the app runs as a runnable JAR, and Actuator for production monitoring.

**Comparison**

| Aspect | Spring MVC | Spring Boot |
|---|---|---|
| Role | Web framework | Setup and convention tooling on top of Spring |
| Configuration | Mostly manual | Auto-configured, overridable |
| Deployment | Typically a WAR on an external container | Typically an executable JAR with an embedded server (WAR is still possible) |
| Setup effort | Higher | Lower |

**When to choose which:** For new projects, use Spring Boot with Spring MVC, which is the default web stack. Plain Spring MVC without Boot mainly appears in legacy applications or where you need full manual control.

**Caveat:** Only the auto-configuration points come from the documentation I read. The rest is general knowledge that I didn't check against sources.

## Sources

1. [Auto-configuration :: Spring Boot](https://docs.spring.io/spring-boot/reference/using/auto-configuration.html)
