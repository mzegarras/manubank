# TLS self-signed del AS de step-up (SEC-018)

El validador del cliente (`validar_url_autorizacion`) es **https-only** + allowlist, así que la URL de
verificación debe ser `https://auth.manubank.test`. Para el demo se usa un **cert self-signed** (no
endurecido — **SEC-018**). Genera `server.key` + `server.crt` con SAN `auth.manubank.test`:

```bash
openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout pago-stepup-as/tls/server.key \
  -out pago-stepup-as/tls/server.crt \
  -days 365 -subj "/CN=auth.manubank.test" \
  -addext "subjectAltName=DNS:auth.manubank.test"
```

- No se versiona (ver `.gitignore`): es material local de demo.
- El navegador mostrará advertencia de certificado — acéptala (solo demo).
- El **polling del MCP** (httpx) sobre este cert self-signed puede requerir confiar en el CA del demo
  (research riesgo 2); decidir al validar en vivo si `AutorizacionStepUpHttp` necesita montar el CA.
