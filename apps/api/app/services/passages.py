"""What the user reads for each style (section 8: the transcript is known because the passage is supplied).

natural, calm and excited match evals/passages.json, the texts phase 0 tests with.
Each takes roughly 10 to 18 seconds to read, inside the 8 to 25 second limit.
"""

STYLES = ("natural", "calm", "excited", "story", "sales", "serious")
REQUIRED_STYLE = "natural"

PASSAGES = {
    "natural": "Every morning I walk to the junction, buy bread from the woman at the corner, and catch the first "
               "bus to work. The ride is long, but I use the time to plan my day and reply to my messages.",
    "calm": "Let us slow down for a moment. Sit comfortably, relax your shoulders, and listen. Nothing here needs "
            "to be rushed. We will take each part gently, and by the end it will all make sense.",
    "excited": "This is the moment we have been waiting for! The new season starts this weekend, the whole team is "
               "ready, and trust me, you do not want to miss a single minute of it!",
    "story": "Long ago, in a village near the river, there lived a girl who could hear the rain before it came. "
             "One evening she heard something else in the wind, and she knew her life was about to change.",
    "sales": "Looking for a phone that lasts all day? This one charges fast, takes sharp pictures at night, and "
             "fits easily in your pocket. Order today and get free delivery anywhere in the city.",
    "serious": "Please listen carefully. If you notice smoke or a burning smell, leave the building at once by the "
               "nearest exit. Do not use the lift, and do not go back inside until you are told it is safe.",
}
