#!/usr/bin/env bash
# Exit immediately on any command failure
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --noinput
python manage.py migrate --noinput
