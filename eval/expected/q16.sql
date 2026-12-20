select
	dla.audiobook_title,
	count(distinct fl.audiobook_chapter_uri) as qt_chapters
from marts.fct_listens fl
inner join marts.dim_listened_audiobooks dla
	on fl.audiobook_uri = dla.audiobook_uri
group by dla.audiobook_title
order by 2 desc, 1 asc
limit 1;
