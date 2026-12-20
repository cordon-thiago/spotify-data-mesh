select
	dle.episode_show_name,
	count(distinct fl.local_date) as qt_days
from marts.fct_listens fl
inner join marts.dim_listened_episodes dle
	on fl.spotify_episode_uri = dle.spotify_episode_uri
group by dle.episode_show_name
order by 2 desc, 1 asc
limit 1;
