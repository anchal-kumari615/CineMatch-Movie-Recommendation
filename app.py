
import ast
import html
import os
import requests
import streamlit as st
from dotenv import load_dotenv
from main import new_df, recommend

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

load_dotenv()

st.set_page_config(
    page_title="CineMatch | Movie Recommendation",
    page_icon="🎬",
    layout="wide"
)

try:
    API_KEY = st.secrets.get("TMDB_API_KEY")
except Exception:
    API_KEY = None

API_KEY = API_KEY or os.getenv("TMDB_API_KEY")

if not API_KEY:
    st.error("TMDB API Key not found. Check your .env or Streamlit Secrets.")
    st.stop()

# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------

if "watchlist" not in st.session_state:
    st.session_state.watchlist = []

if "search_history" not in st.session_state:
    st.session_state.search_history = []

if "tmdb_search_clicked" not in st.session_state:
    st.session_state.tmdb_search_clicked = False

if "tmdb_search_query" not in st.session_state:
    st.session_state.tmdb_search_query = ""

# --------------------------------------------------
# TMDB GENRES
# --------------------------------------------------

TMDB_GENRES = {
    28: "Action", 12: "Adventure", 16: "Animation",
    35: "Comedy", 80: "Crime", 99: "Documentary",
    18: "Drama", 10751: "Family", 14: "Fantasy",
    36: "History", 27: "Horror", 10402: "Music",
    9648: "Mystery", 10749: "Romance",
    878: "Science Fiction", 10770: "TV Movie",
    53: "Thriller", 10752: "War", 37: "Western"
}

# --------------------------------------------------
# MOOD-BASED GENRE MAPPING
# --------------------------------------------------

MOOD_GENRES = {
    "😊 Happy": ["Comedy", "Family", "Animation"],
    "😢 Sad": ["Drama", "Romance"],
    "❤️ Romantic": ["Romance", "Drama"],
    "🔥 Excited": ["Action", "Adventure", "Thriller"],
    "😱 Scared": ["Horror", "Thriller", "Mystery"],
    "🤔 Thoughtful": ["Mystery", "Science Fiction", "Drama"]
}


# --------------------------------------------------
# GET GENRES
# --------------------------------------------------

def get_genres(genre_data):
    try:
        if isinstance(genre_data, str):
            genres = ast.literal_eval(genre_data)
        elif isinstance(genre_data, list):
            genres = genre_data
        else:
            return []

        if all(isinstance(g, str) for g in genres):
            return genres

        return [
            genre["name"]
            for genre in genres
            if isinstance(genre, dict) and "name" in genre
        ]

    except (ValueError, TypeError, SyntaxError):
        return []

# --------------------------------------------------
# FETCH MOVIE POSTER
# --------------------------------------------------

@st.cache_data(ttl=3600)
def fetch_poster(movie_title):

    url = "https://api.themoviedb.org/3/search/movie"

    params = {
        "api_key": API_KEY,
        "query": movie_title
    }

    try:
        response = requests.get(url, params=params, timeout=20)
        response.raise_for_status()

        results = response.json().get("results", [])

        if results and results[0].get("poster_path"):
            return (
                "https://image.tmdb.org/t/p/w500"
                + results[0]["poster_path"]
            )

        return None

    except requests.exceptions.RequestException:
        return None

# --------------------------------------------------
# FETCH MOVIE DETAILS
# --------------------------------------------------

@st.cache_data(ttl=3600)
def fetch_movie_details(movie_title):

    search_url = "https://api.themoviedb.org/3/search/movie"

    params = {
        "api_key": API_KEY,
        "query": movie_title
    }

    try:
        response = requests.get(
            search_url,
            params=params,
            timeout=20
        )
        response.raise_for_status()

        results = response.json().get("results", [])

        if not results:
            return None

        movie_id = results[0]["id"]

        details_url = (
            f"https://api.themoviedb.org/3/movie/{movie_id}"
        )

        details_response = requests.get(
            details_url,
            params={"api_key": API_KEY},
            timeout=20
        )

        details_response.raise_for_status()

        return details_response.json()

    except requests.exceptions.RequestException:
        return None

# --------------------------------------------------
# FETCH BETTER RECOMMENDATIONS FROM TMDB
# --------------------------------------------------

@st.cache_data(ttl=3600)
def fetch_tmdb_recommendations(
    movie_id,
    source_language="hi",
    source_genre_ids=None
):

    endpoints = [
        f"https://api.themoviedb.org/3/movie/{movie_id}/recommendations",
        f"https://api.themoviedb.org/3/movie/{movie_id}/similar"
    ]

    source_genre_ids = set(source_genre_ids or [])
    collected = {}

    for url in endpoints:

        params = {
            "api_key": API_KEY,
            "language": "en-US",
            "page": 1
        }

        try:
            response = requests.get(
                url,
                params=params,
                timeout=20
            )

            response.raise_for_status()

            movies = response.json().get("results", [])

            for movie in movies:

                result_id = movie.get("id")

                rating = float(
                    movie.get("vote_average") or 0
                )

                vote_count = int(
                    movie.get("vote_count") or 0
                )

                if not result_id:
                    continue

                if rating < 5.0 or vote_count < 20:
                    continue

                movie_genres = set(
                    movie.get("genre_ids") or []
                )

                genre_matches = len(
                    source_genre_ids.intersection(movie_genres)
                )

                language = movie.get("original_language")

                movie["_genre_matches"] = genre_matches

                movie["_same_language"] = (
                    language == source_language
                )

                collected[result_id] = movie

        except requests.exceptions.RequestException:
            continue

    results = list(collected.values())

    # Prefer movies with matching genres.
    genre_matched = [
        movie for movie in results
        if movie["_genre_matches"] > 0
    ]

    if genre_matched:
        results = genre_matched

    # Rank by language, genre, rating and votes.
    results.sort(
        key=lambda movie: (
            movie["_same_language"],
            movie["_genre_matches"],
            movie.get("vote_average", 0),
            movie.get("vote_count", 0)
        ),
        reverse=True
    )

    for movie in results:
        movie.pop("_genre_matches", None)
        movie.pop("_same_language", None)

    return results[:10]

# --------------------------------------------------
# RENDER MOVIE CARD
# --------------------------------------------------

def render_movie_card(
    poster_url,
    title,
    rating,
    release_date,
    genres=None,
    overview=""
):

    if poster_url:
        st.image(
            poster_url,
            use_container_width=True
        )
    else:
        st.markdown("🎬 Poster not available")

    safe_title = html.escape(str(title or "Unknown"))
    safe_rating = html.escape(str(rating or "N/A"))
    safe_date = html.escape(str(release_date or "Not available"))

    genre_html = " ".join(
    f"<span class='genre-tag'>{html.escape(str(genre))}</span>"
    for genre in (genres or []) if genre
)
    safe_overview = html.escape(
        str(overview or "Overview not available.")
    )

    if len(safe_overview) > 185:
        safe_overview = safe_overview[:182] + "..."

    st.markdown(
        f"""
        <div class="movie-card">
            <h4>{safe_title}</h4>
            <div class="movie-meta">
                ⭐ {safe_rating} | 📅 {safe_date}
            </div>
            <div>{genre_html}</div>
            <div class="movie-overview">
                {safe_overview}
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

# --------------------------------------------------
# WATCHLIST FUNCTION
# --------------------------------------------------

def add_to_watchlist(movie):

    movie_id = str(movie["id"])

    existing_ids = [
        str(item["id"])
        for item in st.session_state.watchlist
    ]

    if movie_id not in existing_ids:

        st.session_state.watchlist.append(movie)

        st.toast(
            "Movie added to Watchlist!",
            icon="❤️"
        )

    else:
        st.info("Movie is already in your Watchlist.")

# --------------------------------------------------
# CUSTOM CSS
# --------------------------------------------------

st.markdown("""
<style>

.stApp {
    background-color: #101018;
    color: white;
}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------
# HEADER
# --------------------------------------------------

st.title("🎬 CINEMATCH")

st.markdown("""
<div style="
    background: linear-gradient(135deg, #20202b, #3b1018);
    padding: 35px;
    border-radius: 15px;
    text-align: center;
">
    <h1 style="color:#E50914;font-size:45px;">
        🎬 CINEMATCH
    </h1>
    <h3 style="color:white;">
        Discover Your Next Favourite Movie
    </h3>
    <p style="color:#cccccc;">
        Find movies you love with our intelligent
        movie recommendation system.
    </p>
    <p style="color:#E50914;font-weight:bold;">
        Search • Discover • Enjoy
    </p>
</div>
""", unsafe_allow_html=True)

st.write("---")



# --------------------------------------------------
# MOOD-BASED RECOMMENDATIONS
# --------------------------------------------------


st.markdown("---")
st.markdown("## 🎭 Find Movies Based on Your Mood")

selected_mood = st.selectbox(
    "How are you feeling today?",
    ["Select Mood"] + list(MOOD_GENRES.keys())
)

if selected_mood != "Select Mood":

    mood_genres = MOOD_GENRES[selected_mood]

    st.info(
        "Recommended genres: " + ", ".join(mood_genres)
    )

    mood_df = new_df[
        new_df["genres"].apply(
            lambda value: any(
                genre in get_genres(value)
                for genre in mood_genres
            )
        )
    ].copy()

    primary_genre = mood_genres[0]

    mood_df["_primary_match"] = mood_df["genres"].apply(
        lambda value: primary_genre in get_genres(value)
    )

    mood_df["_genre_matches"] = mood_df["genres"].apply(
        lambda value: sum(
            genre in get_genres(value)
            for genre in mood_genres
        )
    )

    mood_df = (
        mood_df.sort_values(
            by=[
                "_primary_match",
                "_genre_matches",
                "vote_count",
                "vote_average"
            ],
            ascending=[False, False, False, False]
        )
        .drop_duplicates(subset="title")
        .head(10)
    )

    if not mood_df.empty:

        st.markdown(
            f"### 🍿 Movies for {selected_mood} Mood"
        )

        cols = st.columns(5)

        for i, (_, movie_data) in enumerate(mood_df.iterrows()):

            poster = fetch_poster(movie_data["title"])

            with cols[i % 5]:

                render_movie_card(
                    poster_url=poster,
                    title=movie_data["title"],
                    rating=movie_data.get("vote_average", "N/A"),
                    release_date=movie_data.get(
                        "release_date", "Not available"
                    ),
                    genres=get_genres(
                        movie_data.get("genres", [])
                    ),
                    overview="Recommended according to your mood."
                )

    else:
        st.warning("No movies found for this mood.")


# --------------------------------------------------
# GENRE FILTER
# --------------------------------------------------

st.markdown("## 🎭 Explore Movies by Genre")

all_genres = sorted({
    genre
    for genre_data in new_df["genres"].dropna()
    for genre in get_genres(genre_data)
})

selected_genre = st.selectbox(
    "Select Movie Genre",
    ["All Genres"] + all_genres
)

if selected_genre == "All Genres":
    genre_df = new_df
else:
    genre_df = new_df[
        new_df["genres"].apply(
            lambda value: selected_genre in get_genres(value)
        )
    ]

st.write("---")

# --------------------------------------------------
# MOVIE SEARCH
# --------------------------------------------------

st.markdown("## 🔍 Find Your Favourite Movie")

search_movie = st.text_input(
    "Search Movie",
    placeholder="Enter movie name..."
)

movie_list = sorted(
    genre_df["title"].dropna().unique()
)

if search_movie.strip():

    filtered_movies = [
        movie for movie in movie_list
        if search_movie.lower() in movie.lower()
    ]

else:
    filtered_movies = movie_list

if filtered_movies:

    selected_movie = st.selectbox(
        "🍿 Select Your Favourite Movie",
        filtered_movies
    )

else:
    selected_movie = None

    if search_movie.strip():
        st.warning(
            "Movie not found in our recommendation dataset."
        )

# --------------------------------------------------
# SEARCH ON TMDB
# --------------------------------------------------

if search_movie.strip():

    if st.button("🔍 Search on TMDB"):

        st.session_state.tmdb_search_clicked = True

        st.session_state.tmdb_search_query = (
            search_movie.strip()
        )

        query = search_movie.strip()

        if query not in st.session_state.search_history:
            st.session_state.search_history.insert(0, query)

        st.session_state.search_history = (
            st.session_state.search_history[:10]
        )

if st.session_state.tmdb_search_clicked:

    tmdb_query = st.session_state.tmdb_search_query

    if tmdb_query:

        tmdb_movie = fetch_movie_details(tmdb_query)

        if tmdb_movie:

            st.markdown("---")
            st.markdown("## 🎬 Movie Found on TMDB")

            col1, col2 = st.columns([1, 2])

            poster_path = tmdb_movie.get("poster_path")

            with col1:

                if poster_path:
                    st.image(
                        "https://image.tmdb.org/t/p/w500" + poster_path,
                        use_container_width=True
                    )
                else:
                    st.write("🎬 Poster not available")

            with col2:

                st.subheader(
                    tmdb_movie.get("title", "Unknown")
                )

                st.write(
                    "⭐ Rating:",
                    tmdb_movie.get("vote_average", "N/A")
                )

                st.write(
                    "📅 Release Date:",
                    tmdb_movie.get("release_date") or "N/A"
                )

                st.write("**Description:**")

                st.write(
                    tmdb_movie.get("overview")
                    or "Description not available."
                )

                if st.button(
                    "❤️ Add to Watchlist",
                    key=f"tmdb_watch_{tmdb_movie['id']}"
                ):

                    add_to_watchlist({
                        "id": tmdb_movie["id"],
                        "title": tmdb_movie.get("title"),
                        "poster_url": (
                            "https://image.tmdb.org/t/p/w500"
                            + poster_path
                            if poster_path else None
                        ),
                        "rating": tmdb_movie.get("vote_average"),
                        "release_date": tmdb_movie.get("release_date")
                    })

            # SIMILAR MOVIES

            st.markdown(
                f"## 🎥 Movies Similar to {tmdb_movie.get('title')}"
            )

            source_language = tmdb_movie.get(
                "original_language", "hi"
            )

            source_genre_ids = [
                genre.get("id")
                for genre in tmdb_movie.get("genres", [])
                if genre.get("id") is not None
            ]

            similar_movies = fetch_tmdb_recommendations(
                tmdb_movie["id"],
                source_language,
                source_genre_ids
            )

            if similar_movies:

                cols = st.columns(5)

                for i, movie in enumerate(similar_movies):

                    with cols[i % 5]:

                        poster_path = movie.get("poster_path")

                        poster_url = (
                            "https://image.tmdb.org/t/p/w500"
                            + poster_path
                            if poster_path else None
                        )

                        movie_genres = [
                            TMDB_GENRES.get(genre_id, "")
                            for genre_id in movie.get("genre_ids", [])
                        ]

                        render_movie_card(
                            poster_url=poster_url,
                            title=movie.get("title"),
                            rating=movie.get("vote_average"),
                            release_date=movie.get("release_date"),
                            genres=movie_genres,
                            overview=movie.get("overview")
                        )

                        if st.button(
                            "❤️ Add to Watchlist",
                            key=f"similar_watch_{movie['id']}"
                        ):

                            add_to_watchlist({
                                "id": movie["id"],
                                "title": movie.get("title"),
                                "poster_url": poster_url,
                                "rating": movie.get("vote_average"),
                                "release_date": movie.get("release_date")
                            })

            else:
                st.info(
                    "No similar movies found. Try another movie."
                )

        else:
            st.error("Movie not found on TMDB either.")

# --------------------------------------------------
# ML-BASED RECOMMENDATIONS
# --------------------------------------------------

st.markdown("---")
st.markdown("## ✨ Movie Recommendations")

if st.button(
    "✨ Recommend Movies",
    disabled=not selected_movie
):

    recommendations = recommend(selected_movie)

    if recommendations:

        st.markdown(
            f"### 🍿 Movies Similar to {selected_movie}"
        )

        cols = st.columns(5)

        for i, movie in enumerate(recommendations):

            movie_data = new_df[
                new_df["title"] == movie
            ].iloc[0]

            details = fetch_movie_details(movie)

            poster = (
                "https://image.tmdb.org/t/p/w500"
                + details["poster_path"]
                if details and details.get("poster_path")
                else fetch_poster(movie)
            )

            movie_genres = (
                [
                    genre.get("name", "")
                    for genre in details.get("genres", [])
                ]
                if details else get_genres(
                    movie_data.get("genres", [])
                )
            )

            with cols[i % 5]:

                render_movie_card(
                    poster_url=poster,
                    title=movie,
                    rating=movie_data.get("vote_average", "N/A"),
                    release_date=movie_data.get(
                        "release_date", "Not available"
                    ),
                    genres=movie_genres,
                    overview=(
                        details.get("overview", "")
                        if details else ""
                    )
                )

                if st.button(
                    "❤️ Add to Watchlist",
                    key=f"local_watch_{i}_{movie}"
                ):

                    add_to_watchlist({
                        "id": movie,
                        "title": movie,
                        "poster_url": poster,
                        "rating": movie_data.get("vote_average"),
                        "release_date": movie_data.get("release_date")
                    })

                with st.expander("📖 More Movie Details"):

                    if details:

                        st.write(
                            details.get("overview")
                            or "Description not available."
                        )

                        st.write(
                            "**Runtime:**",
                            details.get("runtime") or "Not available"
                        )

                    else:
                        st.write(
                            "Movie details are currently unavailable."
                        )

    else:
        st.warning("No recommendations found.")

# --------------------------------------------------
# TOP RATED MOVIES
# --------------------------------------------------

st.markdown("---")

if st.button("⭐ Show Top Rated Movies"):

    top_movies = (
        new_df.sort_values(
            by="vote_average",
            ascending=False
        )
        .drop_duplicates(subset="title")
        .head(5)
    )

    st.markdown("## ⭐ Top 5 Highest Rated Movies")

    cols = st.columns(5)

    for i, (_, movie_data) in enumerate(
        top_movies.iterrows()
    ):

        with cols[i]:

            poster = fetch_poster(movie_data["title"])

            render_movie_card(
                poster_url=poster,
                title=movie_data["title"],
                rating=movie_data.get("vote_average", "N/A"),
                release_date=movie_data.get(
                    "release_date", "Not available"
                ),
                genres=get_genres(
                    movie_data.get("genres", [])
                ),
                overview="Discover this top-rated movie."
            )

# --------------------------------------------------
# SEARCH HISTORY
# --------------------------------------------------

st.markdown("---")
st.markdown("## 🔎 Search History")

if st.session_state.search_history:

    for item in st.session_state.search_history:
        st.write("🎬", item)

    if st.button("🗑️ Clear Search History"):
        st.session_state.search_history = []
        st.rerun()

else:
    st.info("Your Search History is empty.")

# --------------------------------------------------
# MY WATCHLIST
# --------------------------------------------------

st.markdown("---")
st.markdown("## ❤️ My Watchlist")

if st.session_state.watchlist:

    watchlist_cols = st.columns(5)

    for i, movie in enumerate(
        st.session_state.watchlist
    ):

        with watchlist_cols[i % 5]:

            if movie.get("poster_url"):
                st.image(
                    movie["poster_url"],
                    use_container_width=True
                )

            st.subheader(movie["title"])

            st.write("⭐ Rating:", movie.get("rating", "N/A"))

            st.write(
                "📅 Release Date:",
                movie.get("release_date") or "N/A"
            )

            if st.button(
                "❌ Remove from Watchlist",
                key=f"remove_{i}_{movie['id']}"
            ):

                st.session_state.watchlist = [
                    item
                    for item in st.session_state.watchlist
                    if item["id"] != movie["id"]
                ]

                st.toast(
                    "Movie removed from Watchlist!",
                    icon="🗑️"
                )

                st.rerun()

else:
    st.info(
        "Your Watchlist is empty. Add your favourite movies!"
    )

# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.markdown("---")

st.markdown(
    "<p style='text-align:center;color:gray;'>"
    "🎬 CineMatch | Discover • Search • Enjoy"
    "</p>",
    unsafe_allow_html=True
)