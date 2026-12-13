# Neo4j knowledge graph

```text
(Customer)-[:USES]->(Service)
(Service)-[:OWNED_BY]->(Team)
(Employee)-[:MEMBER_OF]->(Team)
(Incident)-[:AFFECTED]->(Service)
(Incident)-[:IMPACTED]->(Customer)
(Decision)-[:ADDRESSES]->(Incident)
(Project)-[:IMPROVES]->(Service)
(Document)-[:MENTIONS]->(any entity)      -- added by the ingestion pipeline
```

## Run Neo4j locally

```bash
docker compose up -d neo4j            # browser: http://localhost:7474  (neo4j / password from .env)
export GRAPH_STORE=neo4j NEO4J_URI=bolt://localhost:7687 NEO4J_USER=neo4j NEO4J_PASSWORD=password
python scripts/seed_graph.py          # builds the graph from sample_data AND writes database/neo4j/seed.cypher
```

`seed.cypher` is generated so students can paste it into Neo4j Browser and see the same graph.

## Queries to try in Neo4j Browser

```cypher
// customers impacted by Payments API incidents in Q2 2026
MATCH p=(s:Service {name:'Payments API'})<-[:AFFECTED]-(i:Incident)-[:IMPACTED]->(c:Customer)
WHERE i.started_at >= '2026-04-01' AND i.started_at < '2026-07-01'
RETURN p;

// which team owns the service and which decisions address its incidents
MATCH (s:Service {name:'Payments API'})-[:OWNED_BY]->(t:Team)
OPTIONAL MATCH (d:Decision)-[:ADDRESSES]->(i:Incident)-[:AFFECTED]->(s)
RETURN t.name, collect(DISTINCT d.decision_number);
```

The agents run exactly these templates (`rag/graph_store.py` → `CYPHER`). Without Neo4j the in-memory
store mirrors them so tests and demos work offline; `GET /graph/query` needs the real database.
