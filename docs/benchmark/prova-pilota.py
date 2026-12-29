"""Throwaway: loading with mapInArrow, columns built in bulk."""
import re, sys, time
import pyarrow as pa
from pyspark.sql import SparkSession, functions as F, Window
src, ns = sys.argv[1], sys.argv[2]
spark = SparkSession.builder.appName("pilot2").config("spark.sql.execution.arrow.maxRecordsPerBatch", "8").getOrCreate(); spark.sparkContext.setLogLevel("ERROR")
schema = "site string, day int, hand string, t long, tab string, bb double, player string, pos int, stack double, win double, raises int, calls int, folds int"
names = [x.split()[0] for x in schema.split(", ")]
types = [pa.string(), pa.int32(), pa.string(), pa.int64(), pa.string(), pa.float64(), pa.string(), pa.int32(), pa.float64(), pa.float64(), pa.int32(), pa.int32(), pa.int32()]
def parse(batches):
    act = re.compile(r"p(\d+) (cbr|cc|f)\b")
    for b in batches:
        cols = [[] for _ in names]
        for content in b.column(0):
            for block in content.as_py().decode().split("\n\n"):
                c = dict(l.split(" = ", 1) for l in block.split("\n") if " = " in l)
                if "players" not in c: continue
                pl = c["players"][2:-2].split("', '"); n = len(pl)
                cnt = {"cbr": [0] * n, "cc": [0] * n, "f": [0] * n}
                for i, k in act.findall(c["actions"]): cnt[k][int(i) - 1] += 1
                h, m, s = c["time"].split(":"); d = int(c["day"])
                w = c.get("winnings")
                vals = ([c["venue"].strip("'")] * n, [d] * n, [c["hand"].strip("'")] * n, [d * 86400 + int(h) * 3600 + int(m) * 60 + int(float(s))] * n, [c["table"].strip("'")] * n,
                        [max(map(float, c["blinds_or_straddles"][1:-1].split(",")))] * n, pl, range(n), map(float, c["starting_stacks"][1:-1].split(",")),
                        map(float, w[1:-1].split(",")) if w else [0.0] * n, cnt["cbr"], cnt["cc"], cnt["f"])
                for col, v in zip(cols, vals): col.extend(v)
        yield pa.RecordBatch.from_arrays([pa.array(c, t) for c, t in zip(cols, types)], names=names)

spark.sql(f"CREATE NAMESPACE IF NOT EXISTS lake.{ns}")
S, E, C = f"lake.{ns}.seats", f"lake.{ns}.sessions", f"lake.{ns}.pairs"
def timed(name, f):
    t = time.time(); f(); print(f"PILOT {name} {time.time()-t:.1f}s", flush=True)

if len(sys.argv) > 3:
    import pyspark.sql.functions as FF
    raw = spark.read.option("lineSep", "\n\n").text(src).select(FF.encode("value", "UTF-8").alias("content"))
    spark.conf.set("spark.sql.execution.arrow.maxRecordsPerBatch", "20000")
else:
    raw = spark.read.format("binaryFile").option("recursiveFileLookup", "true").load(src).select("content")
def load(): raw.mapInArrow(parse, schema).writeTo(S).using("iceberg").partitionedBy("site", "day").createOrReplace()
def sess():
    w = Window.partitionBy("site", "player").orderBy("t")
    d = spark.table(S).withColumn("new", (F.col("t") - F.lag("t").over(w) > 1800).cast("int")).withColumn("sid", F.sum(F.coalesce("new", F.lit(0))).over(w))
    d.groupBy("site", "player", "sid").agg(F.min("t").alias("start"), F.max("t").alias("end"), F.count("*").alias("hands"), F.countDistinct("tab").alias("tables"), F.avg("raises").alias("raises"), F.sum("win").alias("win")).writeTo(E).createOrReplace()
def pairs():
    a = spark.table(S).select("site", "hand", F.col("player").alias("p1")); b = spark.table(S).select("site", "hand", F.col("player").alias("p2"))
    a.join(b, ["site", "hand"]).where("p1 < p2").groupBy("site", "p1", "p2").count().writeTo(C).createOrReplace()

timed("loading", load); timed("sessions", sess); timed("collusion", pairs)
print("PILOT rows", spark.table(S).count(), spark.table(E).count(), spark.table(C).count(), flush=True)
