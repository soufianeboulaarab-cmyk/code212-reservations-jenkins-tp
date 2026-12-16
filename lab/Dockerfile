FROM docker:29-cli AS docker_cli
FROM maven:3.9.11-eclipse-temurin-21 AS maven_cli
FROM jenkins/jenkins:lts-jdk21
COPY --from=docker_cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=maven_cli /usr/share/maven /opt/maven
ENV PATH="/opt/maven/bin:${PATH}"
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
COPY setup.groovy /usr/share/jenkins/ref/init.groovy.d/setup.groovy
