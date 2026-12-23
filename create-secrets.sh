#!/bin/bash
# Sirf pehli dafa chalayen. Passwords Git mein save nahi hote.
set -e
APP=$(openssl rand -hex 16); ROOT=$(openssl rand -hex 16)
kubectl create secret generic mysql-secret -n mysql-db \
  --from-literal=MYSQL_ROOT_PASSWORD=$ROOT --from-literal=MYSQL_DATABASE=expenses \
  --from-literal=MYSQL_USER=appuser --from-literal=MYSQL_PASSWORD=$APP
kubectl create secret generic flask-db-secret -n flask-app \
  --from-literal=DB_NAME=expenses --from-literal=DB_USER=appuser --from-literal=DB_PASSWORD=$APP
