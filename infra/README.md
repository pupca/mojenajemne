# Provoz

Produkce běží na jednom serveru v AWS (Stockholm, `eu-north-1`, region bez jiných služeb účtu; účet `993298895423`, profil `veracity-serverless`). Server je EC2 `t4g.small` s Amazon Linuxem 2023 a celou aplikací v Docker Compose. Zvenku jsou otevřené jen porty 80 a 443. SSH otevřené není, přístup vede přes AWS Session Manager.

```
internet ─ 80/443 ─ Caddy (HTTPS, SPA, /api, /accounts) ─ backend (gunicorn)
                                                         ├ worker, beat (Celery) ─ redis
                                                         └ db (PostgreSQL 16)
127.0.0.1:8080 ─ Caddy ─ backend (kontrola po nasazení v deploy.sh)
```

| Co | Kde |
|---|---|
| Adresy | `mojenajemne.cz` je veřejný web (úvod a ochrana osobních údajů, `frontend/site/`), `app.mojenajemne.cz` aplikace. Obojí obsluhuje Caddy v obrazu `web`. |
| Infrastruktura | `infra/terraform/` (stav v S3 `mojenajemne-tfstate-eu-north-1-993298895423`) |
| První start serveru | `infra/terraform/cloud-init.sh`: Docker, swap, datový disk, časovače záloh a aktualizací |
| Stack na serveru | `infra/server/compose.yaml`, `deploy.sh`, `backup.sh` v `/opt/mojenajemne` |
| Data | Samostatný šifrovaný disk `/srv/data` (PostgreSQL, certifikáty, doručená avíza). Přežije výměnu serveru. |
| Nahrané soubory | Fotky, dokumenty a podepsaná PDF v soukromém S3 `mojenajemne-files-eu-north-1-993298895423` (`files.tf`): verzování, šifrování, jen TLS, staré verze 90 dní. Aplikace má vlastního IAM uživatele jen pro tento bucket (`FILES_S3_*` v Parameter Store), soubory uživatelům posílá sama po kontrole oprávnění. |
| Konfigurace a tajné údaje | Parameter Store `/mojenajemne/prod/*`. `deploy.sh` z nich skládá `.env`, které může číst jen root. |
| Obrazy | ECR `mojenajemne-backend` a `mojenajemne-web` (arm64), tag = commit |
| Zálohy | Každou noc `pg_dump` do S3 `mojenajemne-prod-eu-north-1-993298895423/backups/db/` (35 dní) a denní snapshot datového disku (7 dní). Nahrané soubory chrání verzování jejich bucketu. |
| E-mail ven | Amazon SES SMTP, doména `mojenajemne.cz` s DKIM |
| Avíza z banky | SES přijímá poštu pro `avize.mojenajemne.cz` (MX u Forpsi) a ukládá ji do `s3://…/inbound/`. Časovač `mojenajemne-inbound` (`inbound-sync.sh`) ji každou minutu přesune do `/srv/data/inbound/new`, worker ji zpracuje (`banking/inbox.py`). Kontejnery tak nepotřebují přístup k AWS. |
| Pošta pro admin@ | SES přijímá `admin@mojenajemne.cz` (MX domény u Forpsi), uloží zprávu do `s3://…/mail/` (30 dní) a Lambda `mojenajemne-mail-forwarder` (`infra/mail-forwarder/`) ji přepošle z `preposlano@mojenajemne.cz` s Reply-To na odesílatele do soukromé schránky z parametru `/mojenajemne/mail/forward-to`. Další adresy přidá proměnná `forward_addresses`. Logy v CloudWatch `/aws/lambda/mojenajemne-mail-forwarder`. |
| DNS | Forpsi (registrátor, jejich jmenné servery, DNSSEC zapnutý). Záznamy podle `terraform output dns_records` se zadávají ručně v administraci Forpsi. |

## Založení (jednou)

```sh
infra/bootstrap-state.sh
cd infra/terraform
terraform init
terraform apply
terraform output dns_records
```

Pak:

1. DNS zůstává u Forpsi, protože doména tam má zapnutý DNSSEC a přesun na jiné jmenné servery by ho vyžadoval vypnout. V administraci Forpsi (Domény → mojenajemne.cz → DNS) zadej záznamy z `dns_records`: A záznamy webu (`mojenajemne.cz`) a aplikace (`app.mojenajemne.cz`), CNAME `www` na web (Caddy ho přesměruje na `mojenajemne.cz`), tři DKIM CNAME pro SES, MX a SPF pro `bounce.`, SPF `-all` pro doménu, DMARC, CAA jen pro Let's Encrypt a MX pro `avize.` (příjem avíz přes SES). Zástupný záznam `*.mojenajemne.cz`, který Forpsi zakládá, je smazaný (5. 12. 2026); neznámé subdomény se nepřekládají. Po výměně serveru (nová Elastic IP) uprav oba A záznamy. Caddy získá certifikát sám, jakmile doména ukazuje na server.
2. V SES požádej o produkční přístup (Account dashboard → Request production access). Do té doby SES doručuje jen na ověřené adresy.
3. V GitHubu nastav proměnné repozitáře `AWS_DEPLOY_ROLE_ARN`, `AWS_INSTANCE_ID` a `OPS_BUCKET` z `terraform output`.
4. Doplň tajné údaje, které Terraform nezná, například:

   ```sh
   aws ssm put-parameter --profile veracity-serverless --region eu-north-1 \
     --type SecureString --name /mojenajemne/prod/GOOGLE_CLIENT_SECRET --value '…'
   ```

   - Google: `GOOGLE_CLIENT_ID` (String) a `GOOGLE_CLIENT_SECRET`. V Google Cloud přidej URI přesměrování `https://app.mojenajemne.cz/accounts/google/login/callback/`. Pro zveřejnění aplikace Google vyžaduje úvodní stránku `https://mojenajemne.cz` a odkaz na `https://mojenajemne.cz/ochrana-osobnich-udaju`.
   - Avíza chodí přes SES (výše), IMAP schránka (`BANK_IMAP_*`) je jen alternativa.

   Změna parametru se projeví při dalším nasazení.

5. Soukromá schránka pro přeposílání pošty (adresa nepatří do repozitáře):

   ```sh
   aws ssm put-parameter --overwrite --name /mojenajemne/mail/forward-to --value 'schranka@example.test'
   aws sesv2 create-email-identity --email-identity 'schranka@example.test'   # jen v sandboxu SES, potvrď odkaz v e-mailu
   ```

   Test forwarderu: `uv run --with pytest pytest infra/mail-forwarder`.

## Nasazení

```sh
git push origin main:deploy
```

Workflow `Deploy` spustí backend, frontend, e2e a docker kontroly. Když projdou, job `production` sestaví obrazy, nahraje je do ECR a `infra/server/` do S3. Pak přes Session Manager spustí `deploy.sh <commit>`: ten načte parametry, stáhne obrazy, provede `migrate` a `collectstatic`, spustí stack a ověří, že backend odpovídá. Návrat ke starší verzi: na serveru `bash /opt/mojenajemne/deploy.sh <starší commit>`. Migrace se tím nevrací.

## Přístup na server

Potřebuješ AWS CLI a [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html).

```sh
ID=$(terraform -chdir=infra/terraform output -raw instance_id)
aws ssm start-session --profile veracity-serverless --region eu-north-1 --target "$ID"
sudo -i; cd /opt/mojenajemne; docker compose ps; docker compose logs -f backend
```

Administrace platformy je v aplikaci na `https://app.mojenajemne.cz/admin` (jen superadmin). Django admin aplikace nemá (#89). Superadmina založí nebo doplní na serveru:

```sh
docker compose exec -T backend python manage.py add_member tvuj@email --superadmin </dev/null
```

Opravy dat mimo aplikaci: `docker compose exec backend python manage.py shell`.

## Obnova ze zálohy

```sh
cd /opt/mojenajemne
aws s3 ls s3://$(sed -n 's/^BACKUP_BUCKET=//p' .env)/backups/db/
aws s3 cp s3://…/backups/db/<čas>.dump /tmp/restore.dump
docker compose stop backend worker beat
docker compose exec -T db pg_restore -U mojenajemne -d mojenajemne --clean --if-exists < /tmp/restore.dump
docker compose up -d
```

Smazaný nebo přepsaný nahraný soubor vrátíš z předchozí verze v bucketu souborů (`aws s3api list-object-versions --bucket mojenajemne-files-… --prefix <cesta>` a `copy-object` se `--copy-source …?versionId=…`).

## Reset produkce (smazat vše a začít znovu)

Jednorázově při změně schématu bez migrací (issue #49, přechod na UUID klíče). Smaže všechny tabulky, nahrané soubory a přihlášení. Pak založí jednoho vlastníka a jeho organizace s novými adresami pro avíza.

1. Nasaď verzi, se kterou má produkce začít (`git push origin main:deploy`). `migrate` nad starou databází nic neudělá a aplikace do kroku 2 hlásí chyby.
2. Na serveru (Session Manager, root):

   ```sh
   bash /opt/mojenajemne/reset.sh --yes-delete-everything <e-mail vlastníka> "Martin Popelák" "Testovací organizace"
   ```

   Skript nejdřív uloží zálohu databáze (`backup.sh`, 35 dní v ops bucketu). Pak zastaví aplikaci, smaže a znovu založí databázi a smaže soubory v bucketu. V bucketu se zapnutým verzováním zůstanou staré verze ještě 90 dní. Potom spustí `deploy.sh` s nasazenou verzí (migrace od `0001_initial`) a `add_member --role owner --superadmin --create-organization …`.
3. Nové adresy pro avíza z výstupu nastav v bance. Přihlas se přes Google a zkontroluj, že vidíš obě organizace.

**Když nová migrace nejde spustit nad starou databází** (např. reset migrací na `0001_initial` v #78 a nová migrace v #80), `reset.sh` nepoužívej. Nasazení v kroku 1 by na `migrate` spadlo a skript by pak nasadil starou verzi z `deployed-tag`. Postup z 6. 12. 2026:

1. Na serveru:
   - `backup.sh`;
   - adresy pro avíza ulož do souboru jen pro roota: `select name, inbound_token from organizations_organization`;
   - `docker compose stop backend worker beat`;
   - `dropdb --force` a `createdb`;
   - smaž soubory v bucketu jako v `reset.sh`.
2. `git push origin main:deploy`. CI spustí `migrate` nad prázdnou databází a aplikaci. Do té doby (asi 15 min) aplikace neběží.
3. Na serveru:
   - spusť `add_member … --create-organization …`;
   - vrať `inbound_token` podle názvů organizací, adresy v bance pak zůstanou stejné. Soubor předej přes stdin: soubor zkopírovaný do kontejneru vlastní root a backend (uživatel 10001) ho nepřečte.

Při ztrátě celého disku vytvoř svazek ze snapshotu a nahraď jím `aws_ebs_volume.data` (`terraform import`), nebo založ prázdný disk a obnov data z S3 podle postupu výše.

## Výměna serveru

Změna `cloud-init.sh` nebo `terraform apply -replace=aws_instance.app` založí nový server. Datový disk a Elastic IP zůstanou. Pak spusť nasazení (`workflow_dispatch` nebo push do `deploy`), protože nový server aplikaci zatím nemá.
