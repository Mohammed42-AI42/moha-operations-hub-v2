set -e
export FLASK_APP=backend.app
for U in sqlite:////tmp/cli.db ${PG:-}; do
  export DATABASE_URL=$U; rm -f /tmp/cli.json* 
  q(){ python -c "from backend.app import *
with app.app_context(): $1"; }
  q "Project.query.delete(); db.session.add(Project(name='keep')); db.session.commit()"
  flask backup /tmp/cli.json
  q "Project.query.delete(); db.session.commit()"
  flask restore /tmp/cli.json || echo "(refused without --yes)"
  flask restore /tmp/cli.json --yes
  q "print('RESTORED', db.engine.dialect.name, [p.name for p in Project.query])"
done
