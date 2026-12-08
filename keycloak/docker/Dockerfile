# [026] Imagen custom de Keycloak que hornea la extensión RAR del step-up de pago (keycloak-rar-extension).
# Build context = raíz del repo (comparte keycloak-rar-extension/ y keycloak/). Multi-stage:
#  1) build del JAR con Maven.  2) copiar a providers/ y `kc.sh build`.
# ⚠️ El combo device-grant+RAR no está soportado por Keycloak de serie (research R1): la extensión es un
#    scaffold; esta imagen es el vehículo para iterarla en vivo.

FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /ext
COPY keycloak-rar-extension/pom.xml ./pom.xml
COPY keycloak-rar-extension/src ./src
RUN mvn -q -B package

FROM quay.io/keycloak/keycloak:26.8 AS keycloak
COPY --from=build /ext/target/keycloak-rar-extension-*.jar /opt/keycloak/providers/
# TLS self-signed para el navegador (sso.manubank.test); material montado por el compose en /opt/keycloak/conf.
RUN /opt/keycloak/bin/kc.sh build
