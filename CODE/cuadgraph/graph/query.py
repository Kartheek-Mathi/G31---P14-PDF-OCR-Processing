from .. import config

NEO4J_EDGES = ("MATCH (c:Contract {contract_id: $cid, graph: $graph})-[r]->(x) "
               "WHERE r.graph = $graph AND x.contract_id = $cid AND type(r) IN $predicates "
               "RETURN r.rid AS rid, c.id AS subject, x.id AS object, r.chunk_id AS chunk_id ORDER BY rid")
NEO4J_CONSTRAINT = "CREATE CONSTRAINT cuad_node_key IF NOT EXISTS FOR (n:CuadNode) REQUIRE (n.id, n.graph) IS UNIQUE"
NEO4J_NODE = {t: f"UNWIND $rows AS row MERGE (n:CuadNode:{t} {{id: row.id, graph: $graph}}) "
                 f"SET n.contract_id = row.contract_id, n.name = row.name" for t in config.NODE_TYPES}
NEO4J_REL = {p: f"UNWIND $rows AS row MATCH (s:CuadNode {{id: row.subject, graph: $graph}}) "
                f"MATCH (o:CuadNode {{id: row.object, graph: $graph}}) "
                f"MERGE (s)-[r:{p} {{rid: row.rid, graph: $graph}}]->(o) "
                f"SET r.quote = row.quote, r.page = row.page, r.chunk_id = row.chunk_id, r.extractor = row.extractor"
             for p in config.PREDICATES}
NEO4J_CONTAINS = ("UNWIND $rows AS row MATCH (s:CuadNode {id: row.contract, graph: $graph}) "
                  "MERGE (c:CuadNode:Clause {id: row.clause, graph: $graph}) SET c.contract_id = row.contract_id "
                  "MERGE (s)-[:CONTAINS {graph: $graph}]->(c)")
NEO4J_CLEAR = "MATCH (n:CuadNode {graph: $graph}) DETACH DELETE n"


class SQLiteGraph:
    backend = "sqlite"

    def __init__(self, con, graph: str):
        self.con, self.graph = con, graph

    def edges(self, contract_id: str) -> list:
        if not contract_id:
            raise ValueError("contract filter is mandatory")
        rows = self.con.execute("SELECT rid, subject, object, chunk_id FROM relations "
                                "WHERE graph=? AND contract_id=? AND accepted=1 ORDER BY rid", (self.graph, contract_id))
        return [(int(r[0]), r[1], r[2], r[3]) for r in rows]


class Neo4jGraph:
    backend = "neo4j"

    def __init__(self, driver, graph: str, database: str = "neo4j"):
        self.driver, self.graph, self.database = driver, graph, database

    def edges(self, contract_id: str) -> list:
        if not contract_id:
            raise ValueError("contract filter is mandatory")
        from neo4j import READ_ACCESS
        with self.driver.session(database=self.database, default_access_mode=READ_ACCESS) as s:
            res = s.run(NEO4J_EDGES, cid=contract_id, graph=self.graph, predicates=list(config.PREDICATES))
            return [(int(r["rid"]), r["subject"], r["object"], r["chunk_id"]) for r in res]


def neighbors(g, contract_id: str, node_ids, max_hops: int) -> list:
    edges = g.edges(contract_id)
    frontier = set(node_ids)
    seen_nodes = set(frontier)
    used = set()
    out = []
    for hop in range(1, max_hops + 1):
        nxt = set()
        for rid, s, o, chunk in edges:
            if rid in used or not (s in frontier or o in frontier):
                continue
            used.add(rid)
            out.append((rid, chunk, hop))
            for n in (s, o):
                if n not in seen_nodes:
                    nxt.add(n)
        seen_nodes |= nxt
        frontier = nxt
        if not frontier:
            break
    return out
