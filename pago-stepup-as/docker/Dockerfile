# [024] Imagen del AS de step-up (Node + node-oidc-provider). Build context = este directorio
# (pago-stepup-as/). Servicio de BORDE: expuesto al navegador por TLS; NO target del gateway.
FROM node:22-alpine

WORKDIR /app

COPY package.json ./
RUN npm install --omit=dev

COPY server.js ./
COPY federacion.js ./
COPY tls ./tls

EXPOSE 9005
CMD ["node", "server.js"]
