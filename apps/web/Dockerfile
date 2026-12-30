FROM node:26-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
EXPOSE 3000
CMD ["sh", "-c", "npm run migrate:auth && npx next dev -H 0.0.0.0 -p 3000"]
