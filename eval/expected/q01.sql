select
	count(distinct fl.listen_id ) qt_listens
from marts.fct_listens fl;