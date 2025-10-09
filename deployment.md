sudo mkdir -p /var/www/pluto/tmp /var/www/pluto/media /var/www/pluto/staticfiles
sudo chown -R www-data:www-data /var/www/pluto/tmp /var/www/pluto/media /var/www/pluto/staticfiles

sudo mkdir -p /var/log/pluto
sudo chown -R www-data:www-data /var/log/pluto

set -a; source .env; set +a
check() { v="$1"; val="$(printenv "$v")"; if [ -z "$val" ]; then echo "❌ $v is MISSING/EMPTY"; else echo "✅ $v is set"; fi; }
for k in POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD POSTGRES_HOST POSTGRES_PORT EMAIL_HOST FILE_UPLOAD_TEMP_DIR; do check "$k"; done

sudo -u www-data -H /var/www/pluto/venv/bin/python /var/www/pluto/manage.py migrate --noinput
sudo -u www-data -H /var/www/pluto/venv/bin/python /var/www/pluto/manage.py collectstatic --noinput
sudo -u www-data -H /var/www/pluto/venv/bin/python /var/www/pluto/manage.py check

sudo -u www-data -H /var/www/pluto/venv/bin/python /var/www/pluto/manage.py check --deploy

sudo -u www-data -H /var/www/pluto/venv/bin/pip install --no-cache-dir -r /var/www/pluto/requirements/base.txt

sudo systemctl daemon-reload
sudo systemctl restart pluto-gunicorn
sudo systemctl reload nginx

systemctl status pluto-gunicorn --no-pager
ls -l /run/pluto/gunicorn.sock
sudo nginx -t && echo "Nginx OK"
sudo tail -n 100 /var/log/nginx/error.log
journalctl -u pluto-gunicorn -n 100 --no-pager

curl -I https://plutobooking.com
