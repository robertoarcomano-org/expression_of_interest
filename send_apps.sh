#!/bin/bash

source .venv/bin/activate
python3 send_applications.py \
  --emails emails.txt \
  --cv CV_Arcomano_Roberto_v2026-12.pdf \
  --role "Engineering Lead" \
  --lang it
deactivate
