"""Everything you'd want to tweak lives here: who you are, what to read, how much."""

# Who the digest is for. The model reads this to decide what matters and to write
# the "why it matters to you" line. Edit it as your goals change.
PROFILE = """
The reader is a student in India who knows classical machine learning (regression,
trees, ensembles, SVMs, clustering, evaluation) and some of the math behind it.
They plan to apply for internships and entry-level jobs in about six months. Their
main goal is financial independence, so practical, employable skills matter more
than hype. They have not yet decided between applied AI / ML engineering, data
science, and research, and they want to see how each path really looks in India.

Interests, roughly in priority order:
1. The Indian ML/AI and startup scene: funding, companies hiring, Indian AI labs and
   products, government policy (e.g. IndiaAI mission), salaries and hiring trends.
2. Applied ML and AI engineering that a newcomer can learn and use: tools, libraries,
   practical techniques, LLM application building, MLOps, data science practice.
3. Career signal: what skills companies want, how people break in, interview and
   portfolio advice, honest takes on the research vs applied vs DS paths.
4. Major global AI developments, but only the ones that will still matter in a month.
5. Radar: new open models, datasets and tools the reader could try or build a project
   with, especially speech/voice, Indian languages, small LLMs, RAG and fine-tuning.
   The point is knowing what exists, as fuel for future project ideas.
6. Occasionally, one good psychology read (research-based, not self-help fluff).

Not interested in: computer vision, crypto, gadget news, funding rounds with no
AI/ML angle, celebrity-founder drama, outrage, hype, or speculative AGI debates.
"""

# Sections in the order they appear in the email, with how many items each may hold.
SECTIONS = [
    ("india", "India: ML & startups", 4),
    ("radar", "Radar: new models, datasets & tools", 4),
    ("applied", "Applied ML & AI", 3),
    ("career", "Career & skills", 2),
    ("paper", "Paper worth a slow read", 1),
    ("world", "Big picture", 2),
    ("mind", "Mind", 1),
]
MAX_ITEMS = 12  # hard cap for the whole email; the point is that it ends
MIN_SCORE = 4   # model rates picks 1-5; below this they're dropped (4 = clearly useful)
MIN_ITEMS = 3   # on slow days, top up to this many with the best score-3 items

# How far back to look for new posts, in hours. A little over a day so nothing
# slips through between runs.
LOOKBACK_HOURS = 30

# (name, feed URL, default section hint, max entries to consider per run)
SOURCES = [
    # India: startups and tech business
    ("Inc42", "https://inc42.com/feed/", "india", 12),
    ("YourStory", "https://yourstory.com/feed", "india", 12),
    ("Analytics India Magazine", "https://analyticsindiamag.com/feed/", "india", 12),
    ("Entrackr", "https://entrackr.com/rss", "india", 10),
    ("ET Startups", "https://economictimes.indiatimes.com/tech/startups/rssfeeds/78570540.cms", "india", 10),
    ("MediaNama", "https://www.medianama.com/feed/", "india", 6),
    # Applied ML, practitioners, careers
    ("Hugging Face Blog", "https://huggingface.co/blog/feed.xml", "applied", 5),
    ("Sebastian Raschka", "https://magazine.sebastianraschka.com/feed", "applied", 3),
    ("Eugene Yan", "https://eugeneyan.com/rss/", "career", 3),
    ("Chip Huyen", "https://huyenchip.com/feed.xml", "career", 3),
    ("Simon Willison", "https://simonwillison.net/atom/everything/", "applied", 6),
    ("Latent Space", "https://www.latent.space/feed", "applied", 3),
    ("Lilian Weng", "https://lilianweng.github.io/index.xml", "paper", 2),
    # Labs and the big picture
    ("Import AI", "https://importai.substack.com/feed", "world", 2),
    ("Google Research", "https://research.google/blog/rss/", "world", 4),
    ("Google DeepMind", "https://deepmind.google/blog/rss.xml", "world", 4),
    ("OpenAI", "https://openai.com/news/rss.xml", "world", 4),
    # Papers: the model picks at most one, so a long list is fine
    ("arXiv cs.LG / stat.ML", "https://rss.arxiv.org/rss/cs.LG+stat.ML", "paper", 25),
    # Psychology, occasional
    ("Psyche", "https://psyche.co/feed", "mind", 4),
    ("Aeon", "https://aeon.co/feed.rss", "mind", 6),
]

# Groq model (override with the GROQ_MODEL env var). Groq retires models now and
# then; see console.groq.com/docs/models for what's current.
GROQ_MODEL = "openai/gpt-oss-120b"

# Keep the ranking prompt under the free tier's per-minute token limit
# (~4 characters per token).
MAX_PROMPT_CHARS = 22000

# Send time is set in .github/workflows/daily.yml (default 07:00 IST).
