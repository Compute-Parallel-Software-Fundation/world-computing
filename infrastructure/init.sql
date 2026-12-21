\getenv app_password OCN_DB_PASSWORD
CREATE ROLE ocn_api LOGIN PASSWORD :'app_password';
GRANT USAGE, CREATE ON SCHEMA public TO ocn_api;
