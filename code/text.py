import duckdb,sys
c=duckdb.connect(sys.argv[1],read_only=True)
c.execute("""copy(select n.wid,n.year,n.title,n.doi,n.abstract_text,s.lang,s.mode,CAST(s.embedding AS FLOAT[]) embedding
 from papers_with_abstract n join lsa s on n.wid=s.wid and n.year=s.year
 where n.wid in (select wid from read_parquet(?)) order by n.wid) to ?""",[sys.argv[2],sys.argv[3]])
