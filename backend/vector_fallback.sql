-- Exact cosine search for PostgreSQL servers without pgvector.
-- Mirrors the only pgvector features in use: '[...]'::vector and the <=> operator.
CREATE DOMAIN public.vector AS text
 CHECK (cardinality(translate(VALUE,'[]','{}')::float8[])=1024);
CREATE FUNCTION public.cosine_distance(a text,b text) RETURNS double precision
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
 SELECT CASE WHEN sum(x*x)=0 OR sum(y*y)=0 THEN 'NaN'::float8
  ELSE 1-greatest(-1,least(1,sum(x*y)/sqrt(sum(x*x)*sum(y*y)))) END
 FROM unnest(translate(a,'[]','{}')::float8[],translate(b,'[]','{}')::float8[]) pairs(x,y)
$$;
CREATE OPERATOR public.<=> (LEFTARG=text,RIGHTARG=text,FUNCTION=public.cosine_distance,COMMUTATOR = <=>);
