# Design Document: Pathseeker

## Overview

Pathseeker is a serverless, AI-powered Smart Tourism platform built on AWS infrastructure. The system enables travelers to discover hidden gems, assess travel safety through AI-computed comfort scores, and access information via both web and SMS interfaces. The architecture prioritizes scalability, multilingual support, and offline accessibility for feature phone users.

The design leverages AWS managed services to minimize operational overhead while ensuring high availability and automatic scaling. Core AI capabilities are powered by AWS Bedrock (Claude 3 Haiku), with AWS Comprehend and Translate handling multilingual support. Data storage uses DynamoDB for fast queries and S3 for bulk storage. The SMS interface via Twilio enables zero-internet access for rural users.

## System Architecture Overview

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         User Interfaces                          │
├──────────────────────┬──────────────────────┬───────────────────┤
│   React Frontend     │    SMS (Twilio)      │   API Clients     │
└──────────┬───────────┴──────────┬───────────┴─────────┬─────────┘
           │                      │                      │
           └──────────────────────┼──────────────────────┘
                                  │
                         ┌────────▼────────┐
                         │  AWS API Gateway │
                         │  (REST + Webhook)│
                         └────────┬─────────┘
                                  │
           ┌──────────────────────┼──────────────────────┐
           │                      │                      │
    ┌──────▼──────┐      ┌───────▼────────┐    ┌───────▼────────┐
    │   Lambda:    │      │    Lambda:     │    │    Lambda:     │
    │  Discovery   │      │  SMS Handler   │    │   AI Chatbot   │
    └──────┬───────┘      └───────┬────────┘    └───────┬────────┘
           │                      │                      │
           │              ┌───────▼────────┐             │
           │              │  AWS Comprehend │            │
           │              │ (Lang Detection)│            │
           │              └───────┬─────────┘            │
           │                      │                      │
           └──────────────────────┼──────────────────────┘
                                  │
                    ┌─────────────┼─────────────┐
                    │             │             │
            ┌───────▼──────┐ ┌───▼────────┐ ┌──▼──────────┐
            │  DynamoDB:   │ │   AWS      │ │    AWS      │
            │    Places    │ │  Bedrock   │ │  Translate  │
            │  Scores      │ │ (Claude)   │ │             │
            │ Verifications│ └────────────┘ └─────────────┘
            └──────────────┘
                    │
            ┌───────▼──────┐
            │   AWS S3:    │
            │  Raw Data    │
            │   Backups    │
            └──────────────┘
```

### Component Responsibilities

**API Gateway**: Routes HTTP requests and SMS webhooks to appropriate Lambda functions, enforces rate limiting (100 req/min/user), handles CORS

**Lambda Functions**:
- `discovery-service`: Queries hidden gems by state/district from DynamoDB
- `sms-handler`: Processes incoming SMS, orchestrates language detection, query routing, response generation
- `ai-chatbot`: Handles conversational queries, maintains session context, generates personalized recommendations
- `score-computer`: Computes travel comfort scores using Bedrock, stores results in DynamoDB
- `community-verifier`: Processes user verification submissions, updates weighted scores

**AWS Bedrock (Claude 3 Haiku)**: Generates AI responses for comfort scores, budget estimates, best time recommendations, and chatbot conversations

**AWS Comprehend**: Detects language of incoming text (SMS or chat messages)

**AWS Translate**: Translates responses between Tamil, Hindi, and English

**DynamoDB Tables**: Stores places, scores, verifications with fast query access

**S3 Buckets**: Stores raw OpenStreetMap data, backup exports, analytics logs

**Twilio**: SMS gateway for sending/receiving text messages


## Database Schema

### DynamoDB Tables

#### Table: `places`

**Purpose**: Store hidden gem location information

**Keys**:
- Partition Key: `state` (String) - Indian state name (e.g., "Tamil Nadu")
- Sort Key: `place_id` (String) - Unique identifier (format: `{district}#{place_name}`)

**Attributes**:
- `place_name` (String) - Name of the location
- `district` (String) - District within the state
- `latitude` (Number) - Geographic latitude
- `longitude` (Number) - Geographic longitude
- `description` (String) - Brief description of the place
- `osm_id` (String) - OpenStreetMap identifier
- `category` (String) - Type of attraction (temple, waterfall, village, etc.)
- `created_at` (Number) - Unix timestamp of record creation
- `updated_at` (Number) - Unix timestamp of last update

**Global Secondary Indexes**:
- `district-index`: Partition Key: `district`, Sort Key: `place_name`

#### Table: `comfort_scores`

**Purpose**: Store AI-computed travel comfort scores

**Keys**:
- Partition Key: `place_id` (String) - References places table
- Sort Key: `score_version` (String) - Format: `v#{timestamp}` for score history

**Attributes**:
- `score` (Number) - Travel comfort score (0-100)
- `confidence_lower` (Number) - Lower bound of confidence interval
- `confidence_upper` (Number) - Upper bound of confidence interval
- `breakdown` (Map) - JSON object with score factors:
  - `infrastructure_score` (Number)
  - `accessibility_score` (Number)
  - `safety_score` (Number)
  - `seasonal_score` (Number)
  - `local_amenities_score` (Number)
- `data_sources` (List) - Array of data sources used for computation
- `computed_at` (Number) - Unix timestamp of score computation
- `expires_at` (Number) - Unix timestamp when score should be recomputed (90 days)
- `is_current` (Boolean) - True for the latest version

**Global Secondary Indexes**:
- `current-scores-index`: Partition Key: `is_current`, Sort Key: `computed_at`

#### Table: `community_verifications`

**Purpose**: Store user-submitted score verifications

**Keys**:
- Partition Key: `place_id` (String) - References places table
- Sort Key: `verification_id` (String) - Format: `{user_hash}#{timestamp}`

**Attributes**:
- `user_rating` (Number) - User-submitted score (0-100)
- `explanation` (String) - User's text explanation (required if rating differs by >20 points)
- `visit_date` (String) - When user visited (ISO 8601 format)
- `submitted_at` (Number) - Unix timestamp of submission
- `user_hash` (String) - Anonymized user identifier
- `language` (String) - Language of explanation (ta, hi, en)

**Global Secondary Indexes**:
- `place-verifications-index`: Partition Key: `place_id`, Sort Key: `submitted_at`

#### Table: `chat_sessions`

**Purpose**: Maintain conversation context for AI chatbot

**Keys**:
- Partition Key: `session_id` (String) - Unique session identifier
- Sort Key: `message_index` (Number) - Sequential message number

**Attributes**:
- `user_message` (String) - User's input message
- `bot_response` (String) - AI-generated response
- `language` (String) - Conversation language (ta, hi, en)
- `timestamp` (Number) - Unix timestamp of message
- `context` (Map) - Conversation context (current place, preferences, etc.)
- `ttl` (Number) - DynamoDB TTL for auto-deletion after 24 hours


## API Endpoints

### REST API (via API Gateway)

#### 1. Discovery Endpoints

**GET /api/v1/places**

Query hidden gems by state and district

Request Parameters:
```json
{
  "state": "Tamil Nadu",
  "district": "Coimbatore",
  "min_score": 60,
  "limit": 20
}
```

Response (200 OK):
```json
{
  "places": [
    {
      "place_id": "Coimbatore#Siruvani_Waterfalls",
      "place_name": "Siruvani Waterfalls",
      "district": "Coimbatore",
      "latitude": 10.9876,
      "longitude": 76.7123,
      "description": "Pristine waterfall with crystal clear water",
      "category": "waterfall",
      "comfort_score": 72,
      "confidence_interval": [68, 76]
    }
  ],
  "count": 1,
  "next_token": null
}
```

**GET /api/v1/places/{place_id}**

Get detailed information for a specific place

Response (200 OK):
```json
{
  "place_id": "Coimbatore#Siruvani_Waterfalls",
  "place_name": "Siruvani Waterfalls",
  "state": "Tamil Nadu",
  "district": "Coimbatore",
  "latitude": 10.9876,
  "longitude": 76.7123,
  "description": "Pristine waterfall with crystal clear water",
  "category": "waterfall",
  "comfort_score": {
    "score": 72,
    "confidence_interval": [68, 76],
    "breakdown": {
      "infrastructure_score": 65,
      "accessibility_score": 70,
      "safety_score": 80,
      "seasonal_score": 75,
      "local_amenities_score": 70
    },
    "computed_at": "2024-01-15T10:30:00Z",
    "community_verifications": 5
  },
  "budget_estimate": {
    "accommodation": "₹500-1500",
    "food": "₹200-500",
    "transport": "₹300-800",
    "activities": "₹100-300",
    "total_range": "₹1100-3100"
  },
  "best_time": {
    "months": ["October", "November", "December", "January"],
    "reason": "Post-monsoon season with full water flow and pleasant weather"
  }
}
```

#### 2. Chatbot Endpoints

**POST /api/v1/chat**

Send message to AI chatbot

Request Body:
```json
{
  "session_id": "uuid-v4-string",
  "message": "Is Siruvani safe for families?",
  "language": "en"
}
```

Response (200 OK):
```json
{
  "session_id": "uuid-v4-string",
  "response": "Yes, Siruvani Waterfalls is generally safe for families. The comfort score is 72/100, with a safety score of 80/100. The area has basic infrastructure and local guides are available. Best to visit during daylight hours and avoid monsoon season for safety.",
  "language": "en",
  "context": {
    "current_place": "Coimbatore#Siruvani_Waterfalls"
  }
}
```

#### 3. Community Verification Endpoints

**POST /api/v1/verifications**

Submit community verification for a place

Request Body:
```json
{
  "place_id": "Coimbatore#Siruvani_Waterfalls",
  "user_rating": 85,
  "explanation": "Visited last week, roads improved significantly",
  "visit_date": "2024-01-10",
  "language": "en"
}
```

Response (201 Created):
```json
{
  "verification_id": "hash123#1705320000",
  "status": "accepted",
  "updated_score": 74
}
```

**GET /api/v1/verifications/{place_id}**

Get community verifications for a place

Response (200 OK):
```json
{
  "place_id": "Coimbatore#Siruvani_Waterfalls",
  "verification_count": 5,
  "average_user_rating": 78,
  "ai_score": 72,
  "weighted_score": 74,
  "recent_verifications": [
    {
      "user_rating": 85,
      "explanation": "Visited last week, roads improved",
      "visit_date": "2024-01-10",
      "submitted_at": "2024-01-15T08:00:00Z"
    }
  ]
}
```

#### 4. SMS Webhook Endpoint

**POST /api/v1/sms/webhook**

Twilio webhook for incoming SMS (called by Twilio, not by users)

Request Body (from Twilio):
```json
{
  "From": "+919876543210",
  "To": "+911234567890",
  "Body": "Siruvani safety score",
  "MessageSid": "SM1234567890"
}
```

Response (200 OK - TwiML):
```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Message>Siruvani Waterfalls: Safety 72/100 (68-76). Good for families. Roads OK. Visit Oct-Jan. Reply DETAILS for more.</Message>
</Response>
```


## SMS Flow

### Step-by-Step SMS Processing

```
User Phone                Twilio              API Gateway           Lambda: SMS Handler
    |                        |                      |                        |
    |--"Siruvani safety"---->|                      |                        |
    |                        |                      |                        |
    |                        |---POST /webhook----->|                        |
    |                        |                      |                        |
    |                        |                      |---invoke-------------->|
    |                        |                      |                        |
    |                        |                      |                        |--parse_message()
    |                        |                      |                        |  extract: place="Siruvani"
    |                        |                      |                        |           query_type="safety"
    |                        |                      |                        |
    |                        |                      |                   AWS Comprehend
    |                        |                      |                        |--detect_language()
    |                        |                      |                        |<-language="en"
    |                        |                      |                        |
    |                        |                      |                   DynamoDB: places
    |                        |                      |                        |--query(place_name="Siruvani")
    |                        |                      |                        |<-place_id, coordinates
    |                        |                      |                        |
    |                        |                      |              DynamoDB: comfort_scores
    |                        |                      |                        |--get_item(place_id)
    |                        |                      |                        |<-score=72, breakdown
    |                        |                      |                        |
    |                        |                      |                   AWS Bedrock
    |                        |                      |                        |--generate_sms_response()
    |                        |                      |                        |  prompt: "Summarize safety
    |                        |                      |                        |   score 72 for SMS in 160 chars"
    |                        |                      |                        |<-response text
    |                        |                      |                        |
    |                        |                      |                   AWS Translate
    |                        |                      |                        |--translate(text, target="en")
    |                        |                      |                        |<-translated text
    |                        |                      |                        |
    |                        |                      |                        |--format_sms()
    |                        |                      |                        |  truncate to 160 chars
    |                        |                      |                        |
    |                        |                      |<---TwiML response------|
    |                        |                      |                        |
    |                        |<--200 OK + TwiML-----|                        |
    |                        |                      |                        |
    |<--SMS: "Siruvani: 72/100"                     |                        |
    |   "Safe for families"                         |                        |
    |                        |                      |                        |
```

### SMS Message Parsing Logic

**Input Patterns Supported**:
1. `{place_name} safety` → Returns comfort score and safety breakdown
2. `{place_name} budget` → Returns budget estimate
3. `{place_name} best time` → Returns best time to visit
4. `{place_name} info` → Returns comprehensive summary
5. `{state} {district} places` → Returns list of hidden gems

**Parsing Algorithm**:
```
1. Normalize input: lowercase, remove extra spaces
2. Detect language using AWS Comprehend
3. Extract keywords: safety, budget, time, info, places
4. Extract location: match against place names in DynamoDB
5. If no match: fuzzy search with Levenshtein distance < 3
6. If still no match: return "Place not found. Try: {suggestions}"
7. Route to appropriate handler based on keyword
```

### SMS Response Formatting

**Constraints**:
- Maximum 160 characters per SMS segment
- Use abbreviations: "Safety" → "Saf", "Comfort" → "Cmft"
- Include score range in format: `72/100 (68-76)`
- End with action prompt: "Reply DETAILS for more"

**Multi-segment Handling**:
- If response > 160 chars, split into segments
- Add continuation: "(1/2)" at end of first segment
- Twilio automatically concatenates on supported phones


## Travel Comfort Score Algorithm

### Score Computation Model

The Travel Comfort Score is computed using a weighted combination of five factors, each scored 0-100:

**Factor Weights**:
1. **Infrastructure Score** (25%): Road quality, signage, parking availability
2. **Accessibility Score** (20%): Distance from major cities, public transport availability
3. **Safety Score** (30%): Crime statistics, emergency services proximity, lighting
4. **Seasonal Score** (15%): Weather conditions, natural hazards, tourist season
5. **Local Amenities Score** (10%): Food, accommodation, medical facilities nearby

**Formula**:
```
Comfort_Score = (Infrastructure × 0.25) + 
                (Accessibility × 0.20) + 
                (Safety × 0.30) + 
                (Seasonal × 0.15) + 
                (Local_Amenities × 0.10)
```

### Data Sources for Each Factor

**Infrastructure Score**:
- OpenStreetMap road classifications (highway tags)
- Government road quality databases
- User-reported road conditions from verifications
- Satellite imagery analysis for parking areas

**Accessibility Score**:
- Distance calculation from nearest city (>100k population)
- Public transport routes from OpenStreetMap
- Bus/train station proximity
- Travel time estimates from Google Maps API

**Safety Score**:
- National Crime Records Bureau district-level data
- Police station proximity (OpenStreetMap)
- Hospital/clinic proximity (OpenStreetMap)
- Street lighting data (if available)
- Community verification safety ratings

**Seasonal Score**:
- Historical weather data (temperature, rainfall)
- Flood/landslide risk zones (government data)
- Tourist season patterns
- Current month adjustment

**Local Amenities Score**:
- Restaurant/food stall count within 5km (OpenStreetMap)
- Accommodation options within 10km (OpenStreetMap)
- Medical facility proximity (OpenStreetMap)
- ATM/bank availability

### Confidence Interval Calculation

The confidence interval reflects data quality and recency:

**Confidence Factors**:
- Data recency: Fresh data (<30 days) = narrow interval
- Data source count: More sources = higher confidence
- Community verification count: More verifications = higher confidence
- Data completeness: Missing factors = wider interval

**Calculation**:
```
Base_Confidence = 95%  # Starting confidence level

# Adjust based on data age
if data_age > 60 days:
    confidence_penalty = (data_age - 60) * 0.1
    Base_Confidence -= confidence_penalty

# Adjust based on source count
if source_count < 3:
    Base_Confidence -= (3 - source_count) * 2

# Adjust based on verifications
if verification_count >= 10:
    Base_Confidence += 5
elif verification_count >= 5:
    Base_Confidence += 2

# Calculate interval width
interval_width = (100 - Base_Confidence) / 2

Confidence_Lower = max(0, Comfort_Score - interval_width)
Confidence_Upper = min(100, Comfort_Score + interval_width)
```

### Community Verification Integration

**Weighted Score Adjustment**:

When community verifications exist, the displayed score is adjusted:

```
if verification_count < 5:
    # AI score dominates
    Displayed_Score = AI_Score
    
elif verification_count < 10:
    # Blend AI and community
    Community_Avg = average(all_user_ratings)
    Displayed_Score = (AI_Score × 0.6) + (Community_Avg × 0.4)
    
else:
    # Community score dominates
    Community_Avg = average(all_user_ratings)
    Displayed_Score = (AI_Score × 0.3) + (Community_Avg × 0.7)
```

**Outlier Detection**:

If community ratings differ significantly from AI score:

```
if abs(Community_Avg - AI_Score) > 30:
    # Flag for manual review
    flag_for_review(place_id, reason="large_discrepancy")
    
    # Trigger score recomputation with fresh data
    schedule_recomputation(place_id, priority="high")
```

**Explanation Requirement**:

Users must provide explanations for large deviations:

```
if abs(user_rating - AI_Score) > 20:
    require_explanation = True
    min_explanation_length = 50  # characters
```


## Data Pipeline

### Hidden Gem Collection from OpenStreetMap

**Step 1: OSM Data Extraction**

```
1. Download OSM extracts for Indian states from Geofabrik
2. Filter for relevant tags:
   - tourism=* (attraction, viewpoint, picnic_site)
   - natural=* (waterfall, peak, beach, cave)
   - historic=* (monument, ruins, archaeological_site)
   - amenity=place_of_worship (temple, church, mosque)
3. Exclude places with high tourism tag values (tourism=yes)
4. Store raw XML/PBF data in S3 bucket: s3://pathseeker-osm-raw/
```

**Step 2: Mainstream Platform Filtering**

```
1. Query TripAdvisor API for each state/district
2. Extract top 50 attractions per district
3. Create exclusion list of mainstream place names
4. Cross-reference OSM places against exclusion list
5. Remove matches (case-insensitive, fuzzy matching)
6. Result: Hidden gems not in mainstream platforms
```

**Step 3: Data Enrichment**

```
For each hidden gem:
1. Geocode to get precise coordinates
2. Calculate distance to nearest city (>100k population)
3. Query Overpass API for nearby amenities (5km radius)
4. Extract road network data for accessibility analysis
5. Store enriched data in DynamoDB places table
```

**Automation**:
- Lambda function: `osm-data-ingestion`
- Trigger: CloudWatch Events (weekly schedule)
- Processing: Batch process 1000 places per invocation
- Duration: ~15 minutes per state

### Review Scraping and Processing

**Data Sources**:
1. Google Maps reviews (via unofficial API)
2. Social media mentions (Twitter, Instagram hashtags)
3. Travel blogs (web scraping with Beautiful Soup)
4. Government tourism websites

**Scraping Process**:

```
1. Lambda function: `review-scraper`
2. For each place_id in DynamoDB:
   a. Search Google Maps for place name + coordinates
   b. Extract reviews (text, rating, date)
   c. Search Twitter for place name + district hashtags
   d. Extract tweets mentioning the place
   e. Store raw text in S3: s3://pathseeker-reviews/{place_id}/
3. Rate limiting: 10 requests/second to avoid blocking
4. Retry logic: Exponential backoff for failed requests
```

**Text Processing**:

```
1. Lambda function: `review-processor`
2. For each raw review file in S3:
   a. Detect language using AWS Comprehend
   b. Translate to English if needed (AWS Translate)
   c. Extract sentiment (AWS Comprehend Sentiment Analysis)
   d. Extract key phrases (AWS Comprehend Key Phrases)
   e. Categorize mentions: safety, infrastructure, accessibility
3. Aggregate results per place:
   - Average sentiment score
   - Keyword frequency (safe, dangerous, clean, dirty, etc.)
   - Temporal trends (improving vs declining)
4. Store processed data in DynamoDB for score computation
```

### Bedrock Data Extraction

**Structured Data Generation**:

AWS Bedrock (Claude 3 Haiku) extracts structured information from unstructured reviews:

**Prompt Template**:
```
You are analyzing travel reviews for {place_name} in {district}, {state}.

Reviews:
{review_text_1}
{review_text_2}
...

Extract the following information in JSON format:
1. Infrastructure quality (0-100): Roads, parking, signage
2. Safety concerns: List any safety issues mentioned
3. Best time to visit: Months recommended by reviewers
4. Budget estimate: Typical costs mentioned
5. Accessibility: How easy is it to reach
6. Local amenities: Food, accommodation, facilities mentioned

Provide confidence scores for each field based on review consistency.

Output JSON only, no explanation.
```

**Response Parsing**:
```json
{
  "infrastructure_quality": {
    "score": 65,
    "confidence": 0.8,
    "evidence": ["roads are decent", "parking available"]
  },
  "safety_concerns": {
    "issues": ["slippery rocks during monsoon"],
    "severity": "low"
  },
  "best_time": {
    "months": ["October", "November", "December"],
    "reason": "post-monsoon, pleasant weather"
  },
  "budget_estimate": {
    "accommodation": "500-1500 INR",
    "food": "200-500 INR",
    "transport": "300-800 INR"
  },
  "accessibility": {
    "score": 70,
    "details": "30km from city, local buses available"
  },
  "local_amenities": {
    "score": 60,
    "available": ["small restaurants", "basic lodges"]
  }
}
```

**Integration with Score Computation**:
```
1. Bedrock-extracted scores feed into comfort score factors
2. Infrastructure quality → Infrastructure Score
3. Accessibility details → Accessibility Score
4. Safety concerns → Safety Score (inverse)
5. Budget and amenities → Local Amenities Score
```


## Multilingual Flow

### Language Detection → Translation → Processing → Response Translation

```
┌─────────────────────────────────────────────────────────────────┐
│                    User Input (Any Language)                     │
│              "சிறுவாணி அருவி பாதுகாப்பானதா?"                    │
│                  (Is Siruvani Falls safe?)                       │
└────────────────────────────┬────────────────────────────────────┘
                             │
                    ┌────────▼────────┐
                    │ AWS Comprehend  │
                    │ Detect Language │
                    └────────┬────────┘
                             │
                    Detected: Tamil (ta)
                             │
                    ┌────────▼────────┐
                    │  AWS Translate  │
                    │  Tamil → English│
                    └────────┬────────┘
                             │
              "Is Siruvani Falls safe?"
                             │
                    ┌────────▼────────┐
                    │  Query Processor│
                    │  Parse Intent   │
                    └────────┬────────┘
                             │
              Intent: safety_query
              Place: Siruvani Falls
                             │
                    ┌────────▼────────┐
                    │   DynamoDB +    │
                    │  AWS Bedrock    │
                    │ Generate Response│
                    └────────┬────────┘
                             │
    "Siruvani Falls has a safety score of 80/100.
     Generally safe for families. Visit during daylight."
                             │
                    ┌────────▼────────┐
                    │  AWS Translate  │
                    │  English → Tamil│
                    └────────┬────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                    Response (Tamil)                              │
│  "சிறுவாணி அருவி 80/100 பாதுகாப்பு மதிப்பெண் பெற்றுள்ளது.      │
│   குடும்பங்களுக்கு பொதுவாக பாதுகாப்பானது."                     │
└──────────────────────────────────────────────────────────────────┘
```

### Language Detection Logic

**AWS Comprehend Integration**:

```python
def detect_language(text):
    """
    Detect language of input text using AWS Comprehend
    Returns: language_code (ta, hi, en) or 'unknown'
    """
    comprehend = boto3.client('comprehend')
    
    response = comprehend.detect_dominant_language(Text=text)
    
    # Get language with highest confidence
    languages = response['Languages']
    top_language = max(languages, key=lambda x: x['Score'])
    
    language_code = top_language['LanguageCode']
    confidence = top_language['Score']
    
    # Map to supported languages
    supported_languages = {
        'ta': 'Tamil',
        'hi': 'Hindi',
        'en': 'English'
    }
    
    if language_code in supported_languages and confidence > 0.7:
        return language_code
    else:
        # Default to English if unsupported or low confidence
        return 'en'
```

### Translation Service

**AWS Translate Integration**:

```python
def translate_text(text, source_lang, target_lang):
    """
    Translate text between supported languages
    """
    # Skip translation if source and target are same
    if source_lang == target_lang:
        return text
    
    translate = boto3.client('translate')
    
    try:
        response = translate.translate_text(
            Text=text,
            SourceLanguageCode=source_lang,
            TargetLanguageCode=target_lang
        )
        return response['TranslatedText']
    
    except Exception as e:
        # Log error and return original text with notice
        logger.error(f"Translation failed: {e}")
        return f"[Translation unavailable] {text}"
```

### Processing Flow

**Complete Multilingual Request Handling**:

```python
def handle_multilingual_request(user_input, channel='web'):
    """
    Process user request with full multilingual support
    """
    # Step 1: Detect input language
    input_language = detect_language(user_input)
    
    # Step 2: Translate to English for processing
    english_query = translate_text(
        text=user_input,
        source_lang=input_language,
        target_lang='en'
    )
    
    # Step 3: Process query (parse intent, query DB, generate response)
    english_response = process_query(english_query)
    
    # Step 4: Translate response back to input language
    localized_response = translate_text(
        text=english_response,
        source_lang='en',
        target_lang=input_language
    )
    
    # Step 5: Format for channel (SMS vs web)
    if channel == 'sms':
        localized_response = format_for_sms(localized_response)
    
    return {
        'response': localized_response,
        'language': input_language,
        'original_query': user_input
    }
```

### Language-Specific Considerations

**Tamil**:
- Script: Tamil script (Unicode range U+0B80 to U+0BFF)
- SMS encoding: Unicode (UCS-2), reduces SMS length to 70 chars
- Common phrases: Cache translations for "safety", "budget", "best time"

**Hindi**:
- Script: Devanagari (Unicode range U+0900 to U+097F)
- SMS encoding: Unicode (UCS-2), reduces SMS length to 70 chars
- Common phrases: Cache translations for frequent queries

**English**:
- Script: Latin (ASCII)
- SMS encoding: GSM-7, allows 160 chars per segment
- No translation needed for processing

### Caching Strategy

To reduce translation costs and latency:

```python
# Cache common translations in DynamoDB
translation_cache = {
    'en->ta': {
        'safety score': 'பாதுகாப்பு மதிப்பெண்',
        'budget estimate': 'பட்ஜெட் மதிப்பீடு',
        'best time to visit': 'செல்ல சிறந்த நேரம்'
    },
    'en->hi': {
        'safety score': 'सुरक्षा स्कोर',
        'budget estimate': 'बजट अनुमान',
        'best time to visit': 'यात्रा का सबसे अच्छा समय'
    }
}

# Check cache before calling AWS Translate
def translate_with_cache(text, source, target):
    cache_key = f"{source}->{target}:{text.lower()}"
    
    if cache_key in translation_cache:
        return translation_cache[cache_key]
    
    # Call AWS Translate and cache result
    translated = translate_text(text, source, target)
    translation_cache[cache_key] = translated
    
    return translated
```


## Security Design

### Encryption

**Data in Transit (TLS 1.3)**:

```
All API endpoints enforce HTTPS with TLS 1.3:

API Gateway Configuration:
- Security Policy: TLS_1_3
- Minimum TLS Version: 1.3
- Certificate: AWS Certificate Manager (ACM)
- HSTS Header: max-age=31536000; includeSubDomains

Lambda to AWS Services:
- All AWS SDK calls use TLS 1.2+ by default
- VPC endpoints for DynamoDB, S3, Bedrock (traffic stays in AWS network)
```

**Data at Rest (AWS KMS)**:

```
DynamoDB Tables:
- Encryption: AWS KMS Customer Managed Key (CMK)
- Key Rotation: Automatic annual rotation enabled
- Key Policy: Restrict access to Lambda execution roles only

S3 Buckets:
- Encryption: SSE-KMS with Customer Managed Key
- Bucket Policy: Enforce encryption on all uploads
- Versioning: Enabled for data recovery

Example KMS Key Policy:
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "Enable Lambda Access",
      "Effect": "Allow",
      "Principal": {
        "AWS": "arn:aws:iam::ACCOUNT:role/PathseekerLambdaRole"
      },
      "Action": [
        "kms:Decrypt",
        "kms:Encrypt",
        "kms:GenerateDataKey"
      ],
      "Resource": "*"
    }
  ]
}
```

### Rate Limiting

**API Gateway Rate Limits**:

```
Per-User Limits (identified by API key or IP):
- Burst: 200 requests
- Steady State: 100 requests per minute

Per-Endpoint Limits:
- /api/v1/chat: 50 requests/min (AI-intensive)
- /api/v1/places: 100 requests/min
- /api/v1/verifications: 20 requests/min (write operations)

SMS Webhook:
- Per phone number: 10 SMS per hour
- Global: 1000 SMS per minute

Implementation:
- API Gateway Usage Plans with API Keys
- Lambda function checks DynamoDB rate limit table
- Return HTTP 429 with Retry-After header when exceeded
```

**Rate Limit Enforcement**:

```python
def check_rate_limit(user_id, endpoint):
    """
    Check if user has exceeded rate limit
    Returns: (allowed: bool, retry_after: int)
    """
    dynamodb = boto3.resource('dynamodb')
    table = dynamodb.Table('rate_limits')
    
    current_minute = int(time.time() / 60)
    key = f"{user_id}:{endpoint}:{current_minute}"
    
    try:
        response = table.update_item(
            Key={'limit_key': key},
            UpdateExpression='ADD request_count :inc',
            ExpressionAttributeValues={':inc': 1},
            ReturnValues='UPDATED_NEW'
        )
        
        count = response['Attributes']['request_count']
        limit = RATE_LIMITS[endpoint]
        
        if count > limit:
            return (False, 60)  # Retry after 60 seconds
        else:
            return (True, 0)
    
    except Exception as e:
        # Fail open: allow request if rate limit check fails
        logger.error(f"Rate limit check failed: {e}")
        return (True, 0)
```

### Phone Number Anonymization

**Hashing Strategy**:

```python
import hashlib
import hmac

def anonymize_phone_number(phone_number, salt=None):
    """
    Create anonymized hash of phone number for logging and storage
    """
    if salt is None:
        # Retrieve salt from AWS Secrets Manager
        salt = get_secret('pathseeker/phone_salt')
    
    # Use HMAC-SHA256 for one-way hashing
    hash_obj = hmac.new(
        key=salt.encode('utf-8'),
        msg=phone_number.encode('utf-8'),
        digestmod=hashlib.sha256
    )
    
    return hash_obj.hexdigest()[:16]  # First 16 chars for brevity
```

**Data Retention Policy**:

```
SMS Logs:
- Store: Anonymized phone hash, message content, timestamp
- Retention: 30 days
- Deletion: DynamoDB TTL auto-deletes after 30 days

Community Verifications:
- Store: Anonymized user hash (not phone number)
- Retention: Indefinite (needed for score computation)
- User cannot be re-identified from hash

CloudWatch Logs:
- Phone numbers: Masked in logs (show only last 4 digits)
- Example: "+91XXXXXX3210"
- Retention: 90 days
```

### API Key Authentication

**API Key Management**:

```
API Gateway API Keys:
- Required for all programmatic access (not SMS or web UI)
- Generated per client/partner
- Rotation: Every 90 days
- Storage: AWS Secrets Manager

Key Permissions:
- Read-only keys: GET endpoints only
- Write keys: POST endpoints for verifications
- Admin keys: All endpoints including analytics

Example Request:
curl -H "x-api-key: YOUR_API_KEY" \
     https://api.pathseeker.com/v1/places?state=Tamil+Nadu
```

### Input Validation and Sanitization

**SQL Injection Prevention**:
- Not applicable: DynamoDB uses parameterized queries (no SQL)

**NoSQL Injection Prevention**:

```python
def sanitize_query_params(params):
    """
    Validate and sanitize user input for DynamoDB queries
    """
    allowed_params = ['state', 'district', 'place_name', 'min_score']
    
    sanitized = {}
    for key, value in params.items():
        if key not in allowed_params:
            continue  # Ignore unexpected parameters
        
        # Type validation
        if key == 'min_score':
            try:
                sanitized[key] = int(value)
                if not 0 <= sanitized[key] <= 100:
                    raise ValueError("Score must be 0-100")
            except ValueError:
                continue  # Skip invalid scores
        else:
            # String parameters: remove special characters
            sanitized[key] = re.sub(r'[^a-zA-Z0-9\s-]', '', str(value))
    
    return sanitized
```

**XSS Prevention**:

```python
def sanitize_user_content(text):
    """
    Sanitize user-submitted content (verifications, chat messages)
    """
    import bleach
    
    # Allow only plain text, strip all HTML tags
    clean_text = bleach.clean(
        text,
        tags=[],  # No HTML tags allowed
        strip=True
    )
    
    # Limit length
    max_length = 500
    if len(clean_text) > max_length:
        clean_text = clean_text[:max_length]
    
    return clean_text
```

### Spam and Abuse Prevention

**Community Verification Spam Detection**:

```python
def detect_spam_verification(user_hash, place_id, rating, explanation):
    """
    Detect and block spam verification submissions
    """
    # Check submission frequency
    recent_submissions = count_user_submissions(user_hash, hours=24)
    if recent_submissions > 5:
        return "rate_limit_exceeded"
    
    # Check for duplicate content
    if is_duplicate_explanation(explanation, place_id):
        return "duplicate_content"
    
    # Check for suspicious patterns
    if len(explanation) < 20 and abs(rating - 50) > 40:
        # Very short explanation with extreme rating
        return "suspicious_pattern"
    
    # Check for profanity or offensive content
    if contains_profanity(explanation):
        return "inappropriate_content"
    
    return "valid"
```

**SMS Abuse Prevention**:

```
Twilio Configuration:
- Toll-free number with spam filtering enabled
- Block numbers after 10 messages in 1 hour
- CAPTCHA challenge for suspicious patterns

Lambda SMS Handler:
- Track message frequency per phone number
- Block after 3 identical messages in 5 minutes
- Require 10-second delay between messages
```


## Frontend Component Structure

### React Application Architecture

```
src/
├── components/
│   ├── Map/
│   │   ├── MapContainer.jsx          # Main map component (Leaflet)
│   │   ├── PlaceMarker.jsx           # Individual place markers
│   │   └── MapControls.jsx           # Zoom, filters, layer controls
│   ├── Search/
│   │   ├── SearchBar.jsx             # State/district search input
│   │   ├── FilterPanel.jsx           # Min score, category filters
│   │   └── SearchResults.jsx         # List of matching places
│   ├── PlaceDetails/
│   │   ├── PlaceCard.jsx             # Place information card
│   │   ├── ComfortScore.jsx          # Score display with breakdown
│   │   ├── BudgetEstimate.jsx        # Budget information
│   │   ├── BestTime.jsx              # Best time to visit
│   │   └── CommunityVerifications.jsx # User verifications list
│   ├── Chatbot/
│   │   ├── ChatWindow.jsx            # Chat interface container
│   │   ├── MessageList.jsx           # Conversation history
│   │   ├── MessageInput.jsx          # User input field
│   │   └── LanguageSelector.jsx      # Tamil/Hindi/English toggle
│   ├── Verification/
│   │   ├── VerificationForm.jsx      # Submit verification form
│   │   └── VerificationList.jsx      # Display existing verifications
│   └── Common/
│       ├── Header.jsx                # App header with navigation
│       ├── Footer.jsx                # Footer with links
│       ├── LanguageToggle.jsx        # Global language selector
│       └── LoadingSpinner.jsx        # Loading indicator
├── services/
│   ├── api.js                        # API client (axios)
│   ├── mapService.js                 # Map utilities
│   └── translationService.js         # Frontend translation cache
├── hooks/
│   ├── usePlaces.js                  # Fetch places data
│   ├── useChat.js                    # Chat session management
│   └── useLanguage.js                # Language preference
├── context/
│   ├── LanguageContext.js            # Global language state
│   └── AuthContext.js                # User authentication (future)
└── App.jsx                           # Root component
```

### Component Responsibilities

#### MapContainer.jsx

**Purpose**: Display interactive map with place markers

**State**:
```javascript
{
  center: [lat, lng],           // Map center coordinates
  zoom: 8,                      // Zoom level
  places: [],                   // Array of place objects
  selectedPlace: null,          // Currently selected place
  filters: {
    minScore: 0,
    category: 'all'
  }
}
```

**Key Functions**:
- `loadPlaces(state, district)`: Fetch places from API
- `handleMarkerClick(placeId)`: Show place details
- `applyFilters()`: Filter visible markers

#### ComfortScore.jsx

**Purpose**: Display travel comfort score with visual breakdown

**Props**:
```javascript
{
  score: 72,
  confidenceInterval: [68, 76],
  breakdown: {
    infrastructure_score: 65,
    accessibility_score: 70,
    safety_score: 80,
    seasonal_score: 75,
    local_amenities_score: 70
  },
  communityVerifications: 5
}
```

**Rendering**:
```jsx
<div className="comfort-score">
  <div className="score-main">
    <span className="score-value">72</span>
    <span className="score-range">(68-76)</span>
  </div>
  
  <div className="score-breakdown">
    <ProgressBar label="Safety" value={80} color="green" />
    <ProgressBar label="Infrastructure" value={65} color="yellow" />
    <ProgressBar label="Accessibility" value={70} color="blue" />
    <ProgressBar label="Seasonal" value={75} color="orange" />
    <ProgressBar label="Amenities" value={70} color="purple" />
  </div>
  
  <div className="community-badge">
    ✓ {5} community verifications
  </div>
</div>
```

#### ChatWindow.jsx

**Purpose**: AI chatbot interface for travel queries

**State**:
```javascript
{
  sessionId: 'uuid',
  messages: [
    { role: 'user', text: 'Is Siruvani safe?', timestamp: '...' },
    { role: 'bot', text: 'Yes, Siruvani...', timestamp: '...' }
  ],
  isTyping: false,
  language: 'en'
}
```

**Key Functions**:
- `sendMessage(text)`: Send user message to API
- `receiveResponse(response)`: Add bot response to messages
- `switchLanguage(lang)`: Change conversation language

**WebSocket Integration** (future enhancement):
```javascript
// Real-time chat using WebSocket
const ws = new WebSocket('wss://api.pathseeker.com/chat');

ws.onmessage = (event) => {
  const response = JSON.parse(event.data);
  addBotMessage(response.text);
};
```

#### VerificationForm.jsx

**Purpose**: Allow users to submit score verifications

**Form Fields**:
```javascript
{
  placeId: 'Coimbatore#Siruvani_Waterfalls',
  userRating: 85,              // 0-100 slider
  explanation: '',             // Text area
  visitDate: '2024-01-10',     // Date picker
  language: 'en'
}
```

**Validation**:
```javascript
function validateVerification(data) {
  const errors = {};
  
  if (data.userRating < 0 || data.userRating > 100) {
    errors.rating = 'Rating must be between 0 and 100';
  }
  
  // Require explanation if rating differs significantly
  const aiScore = getCurrentAIScore(data.placeId);
  if (Math.abs(data.userRating - aiScore) > 20) {
    if (data.explanation.length < 50) {
      errors.explanation = 'Please provide detailed explanation (min 50 chars)';
    }
  }
  
  if (!data.visitDate) {
    errors.visitDate = 'Visit date is required';
  }
  
  return errors;
}
```

### State Management

**Context API for Global State**:

```javascript
// LanguageContext.js
const LanguageContext = createContext();

export function LanguageProvider({ children }) {
  const [language, setLanguage] = useState('en');
  
  // Persist language preference
  useEffect(() => {
    const saved = localStorage.getItem('language');
    if (saved) setLanguage(saved);
  }, []);
  
  const changeLanguage = (lang) => {
    setLanguage(lang);
    localStorage.setItem('language', lang);
  };
  
  return (
    <LanguageContext.Provider value={{ language, changeLanguage }}>
      {children}
    </LanguageContext.Provider>
  );
}
```

### API Service Layer

**Centralized API Client**:

```javascript
// services/api.js
import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_URL;

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json'
  }
});

// Request interceptor for language header
apiClient.interceptors.request.use((config) => {
  const language = localStorage.getItem('language') || 'en';
  config.headers['Accept-Language'] = language;
  return config;
});

// Response interceptor for error handling
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 429) {
      // Rate limit exceeded
      const retryAfter = error.response.headers['retry-after'];
      throw new Error(`Rate limit exceeded. Retry after ${retryAfter}s`);
    }
    throw error;
  }
);

export const placesAPI = {
  getPlaces: (state, district, filters) => 
    apiClient.get('/api/v1/places', { params: { state, district, ...filters } }),
  
  getPlaceDetails: (placeId) => 
    apiClient.get(`/api/v1/places/${placeId}`),
  
  submitVerification: (data) => 
    apiClient.post('/api/v1/verifications', data)
};

export const chatAPI = {
  sendMessage: (sessionId, message, language) => 
    apiClient.post('/api/v1/chat', { session_id: sessionId, message, language })
};
```

### Offline Support

**Service Worker for Caching**:

```javascript
// public/service-worker.js
const CACHE_NAME = 'pathseeker-v1';
const urlsToCache = [
  '/',
  '/static/css/main.css',
  '/static/js/main.js',
  '/manifest.json'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(urlsToCache))
  );
});

self.addEventListener('fetch', (event) => {
  event.respondWith(
    caches.match(event.request)
      .then((response) => {
        // Return cached version or fetch from network
        return response || fetch(event.request);
      })
  );
});
```

**Offline Indicator**:

```javascript
// hooks/useOnlineStatus.js
export function useOnlineStatus() {
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  
  useEffect(() => {
    const handleOnline = () => setIsOnline(true);
    const handleOffline = () => setIsOnline(false);
    
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);
  
  return isOnline;
}

// Usage in component
function App() {
  const isOnline = useOnlineStatus();
  
  return (
    <>
      {!isOnline && (
        <div className="offline-banner">
          ⚠️ You are offline. Showing cached data.
        </div>
      )}
      {/* Rest of app */}
    </>
  );
}
```


## Components and Interfaces

### Lambda Function Interfaces

**Discovery Service Lambda**:
```python
def lambda_handler(event, context):
    """
    Query hidden gems by geographic location
    
    Input: {
        'state': str,
        'district': str,
        'min_score': int (optional),
        'limit': int (optional, default 20)
    }
    
    Output: {
        'places': List[Place],
        'count': int,
        'next_token': str (optional)
    }
    """
```

**SMS Handler Lambda**:
```python
def lambda_handler(event, context):
    """
    Process incoming SMS from Twilio webhook
    
    Input: {
        'From': str (phone number),
        'To': str (Twilio number),
        'Body': str (message text),
        'MessageSid': str
    }
    
    Output: TwiML response XML
    """
```

**AI Chatbot Lambda**:
```python
def lambda_handler(event, context):
    """
    Handle chatbot conversation
    
    Input: {
        'session_id': str,
        'message': str,
        'language': str ('ta', 'hi', 'en')
    }
    
    Output: {
        'session_id': str,
        'response': str,
        'language': str,
        'context': dict
    }
    """
```

**Score Computer Lambda**:
```python
def lambda_handler(event, context):
    """
    Compute travel comfort score for a place
    
    Input: {
        'place_id': str,
        'force_recompute': bool (optional)
    }
    
    Output: {
        'place_id': str,
        'score': float,
        'confidence_interval': [float, float],
        'breakdown': dict,
        'computed_at': str (ISO 8601)
    }
    """
```

**Community Verifier Lambda**:
```python
def lambda_handler(event, context):
    """
    Process community verification submission
    
    Input: {
        'place_id': str,
        'user_rating': int,
        'explanation': str,
        'visit_date': str,
        'language': str
    }
    
    Output: {
        'verification_id': str,
        'status': str ('accepted', 'rejected'),
        'updated_score': float (optional)
    }
    """
```

## Data Models

### Place Model

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class Place:
    place_id: str                    # Format: "{district}#{place_name}"
    place_name: str
    state: str
    district: str
    latitude: float
    longitude: float
    description: str
    osm_id: str
    category: str                    # waterfall, temple, village, etc.
    created_at: int                  # Unix timestamp
    updated_at: int                  # Unix timestamp
```

### Comfort Score Model

```python
@dataclass
class ScoreBreakdown:
    infrastructure_score: float      # 0-100
    accessibility_score: float       # 0-100
    safety_score: float             # 0-100
    seasonal_score: float           # 0-100
    local_amenities_score: float    # 0-100

@dataclass
class ComfortScore:
    place_id: str
    score: float                     # 0-100
    confidence_lower: float          # Lower bound
    confidence_upper: float          # Upper bound
    breakdown: ScoreBreakdown
    data_sources: list[str]
    computed_at: int                 # Unix timestamp
    expires_at: int                  # Unix timestamp (90 days)
    is_current: bool
```

### Community Verification Model

```python
@dataclass
class CommunityVerification:
    verification_id: str             # Format: "{user_hash}#{timestamp}"
    place_id: str
    user_rating: float               # 0-100
    explanation: str
    visit_date: str                  # ISO 8601 format
    submitted_at: int                # Unix timestamp
    user_hash: str                   # Anonymized identifier
    language: str                    # 'ta', 'hi', 'en'
```

### Chat Session Model

```python
@dataclass
class ChatMessage:
    message_index: int
    user_message: str
    bot_response: str
    timestamp: int
    
@dataclass
class ChatSession:
    session_id: str
    messages: list[ChatMessage]
    language: str
    context: dict                    # Current place, preferences, etc.
    ttl: int                        # DynamoDB TTL (24 hours)
```


## Correctness Properties

A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.

### Property 1: Geographic Query Filtering

*For any* state and district query, all returned Hidden_Gems should have matching state and district values.

**Validates: Requirements 1.1**

### Property 2: Place Data Completeness

*For any* Hidden_Gem returned by the Discovery_Service, the place object should contain all required fields: place_name, coordinates (latitude, longitude), and description.

**Validates: Requirements 1.3**

### Property 3: Mainstream Exclusion

*For any* place in the Discovery_Service results, that place should not appear in the list of top 50 mainstream platform attractions for that district.

**Validates: Requirements 1.4**

### Property 4: Review Count Eligibility

*For any* place with fewer than 100 TripAdvisor reviews, the Discovery_Service should classify it as eligible for inclusion as a Hidden_Gem.

**Validates: Requirements 1.5**

### Property 5: Score Range Validity

*For any* computed Travel_Comfort_Score, the score value should be between 0 and 100 inclusive.

**Validates: Requirements 2.1**

### Property 6: Confidence Interval Presence

*For any* Travel_Comfort_Score, the score object should include both confidence_lower and confidence_upper values.

**Validates: Requirements 2.3**

### Property 7: Score Breakdown Completeness

*For any* Travel_Comfort_Score, the breakdown should contain all five required factors: infrastructure_score, accessibility_score, safety_score, seasonal_score, and local_amenities_score.

**Validates: Requirements 2.4**

### Property 8: Score Display Completeness

*For any* score display operation, the output should include the numerical score, confidence interval, and score breakdown together.

**Validates: Requirements 2.5**

### Property 9: Score Storage Round-Trip

*For any* computed Travel_Comfort_Score, storing it in the Place_Database and then retrieving it should return an equivalent score object.

**Validates: Requirements 2.6**

### Property 10: Score Expiration Recomputation

*For any* Travel_Comfort_Score with computed_at timestamp older than 90 days, the system should trigger recomputation when queried.

**Validates: Requirements 2.7**

### Property 11: Supported Language Validation

*For any* language code provided to the Translation_Service, if the code is 'ta', 'hi', or 'en', it should be accepted; otherwise, it should default to 'en'.

**Validates: Requirements 3.1**

### Property 12: Response Language Matching

*For any* user query in a Supported_Language, the generated response should be in the same language as the query.

**Validates: Requirements 3.3**

### Property 13: Conversation Context Preservation

*For any* chat session, sending multiple messages should preserve context from previous messages within the same session.

**Validates: Requirements 3.6**

### Property 14: SMS Message Parsing

*For any* valid SMS_Query containing a place name and query keyword (safety, budget, time, info), the parser should correctly extract both the place name and query type.

**Validates: Requirements 4.2**

### Property 15: Query Routing Correctness

*For any* parsed query with a specific intent (safety, budget, timing), the system should route it to the appropriate handler function.

**Validates: Requirements 4.3**

### Property 16: SMS Length Constraint

*For any* SMS response generated by the SMS_Gateway, each segment should be 160 characters or fewer.

**Validates: Requirements 4.5**

### Property 17: SMS Segmentation

*For any* response text exceeding 160 characters, the SMS_Gateway should split it into multiple segments with continuation indicators (e.g., "(1/2)", "(2/2)").

**Validates: Requirements 4.6**

### Property 18: SMS Language Detection

*For any* incoming SMS_Query, the Translation_Service should detect its language and return a valid language code.

**Validates: Requirements 4.7**

### Property 19: SMS Language Round-Trip

*For any* SMS_Query in a specific language, the response should be delivered in the same language as the query.

**Validates: Requirements 4.8**

### Property 20: Safety Query Response Structure

*For any* chatbot query about safety, the response should include the Travel_Comfort_Score and Score_Breakdown for the queried location.

**Validates: Requirements 5.2**

### Property 21: Budget Query Response Structure

*For any* chatbot query about budget, the response should include Budget_Estimate with all four cost categories: accommodation, food, transport, and activities.

**Validates: Requirements 5.3**

### Property 22: Timing Query Response Structure

*For any* chatbot query about best time to visit, the response should include a Best_Time_Window with recommended months and seasonal reasoning.

**Validates: Requirements 5.4**

### Property 23: Chat Context Window Limit

*For any* chat session, the system should maintain context for up to 10 message exchanges, after which older messages may be dropped from context.

**Validates: Requirements 5.5**

### Property 24: Multilingual Chat Support

*For any* Supported_Language ('ta', 'hi', 'en'), the AI_Chatbot should accept and respond to queries in that language.

**Validates: Requirements 5.8**

### Property 25: Verification Rating Range

*For any* community verification submission, the user_rating should be between 0 and 100 inclusive, or the submission should be rejected.

**Validates: Requirements 6.1**

### Property 26: Explanation Requirement for Large Deviations

*For any* verification submission where the user_rating differs from the AI score by more than 20 points, the system should require a text explanation of at least 50 characters.

**Validates: Requirements 6.2**

### Property 27: Weighted Score Computation

*For any* place with multiple community verifications, the displayed score should be a weighted average of AI score and community ratings according to the verification count thresholds.

**Validates: Requirements 6.3**

### Property 28: Verification Count Display

*For any* Travel_Comfort_Score display, the number of community verifications should be shown alongside the score.

**Validates: Requirements 6.4**

### Property 29: Community Score Weighting Threshold

*For any* place with 10 or more community verifications, the displayed score should reflect 70% community input and 30% AI computation.

**Validates: Requirements 6.5**

### Property 30: Score Discrepancy Flagging

*For any* place where community ratings consistently differ from the AI score by more than 30 points, the system should flag it for manual review.

**Validates: Requirements 6.6**

### Property 31: Database Schema Completeness

*For any* place record stored in the Place_Database, it should contain all required fields: location name, coordinates, description, Travel_Comfort_Score, Confidence_Interval, Score_Breakdown, and timestamp.

**Validates: Requirements 7.2**

### Property 32: Rate Limit Enforcement

*For any* user making more than 100 API requests in a 1-minute window, the 101st request should receive an HTTP 429 status code.

**Validates: Requirements 8.4**

### Property 33: Place Marker Click Response

*For any* Hidden_Gem marker clicked on the map interface, the system should display all four information components: Travel_Comfort_Score, Score_Breakdown, Budget_Estimate, and Best_Time_Window.

**Validates: Requirements 9.3**

### Property 34: Score Filtering

*For any* minimum score filter value N, all displayed Hidden_Gems should have Travel_Comfort_Score >= N.

**Validates: Requirements 9.4**

### Property 35: UI Language Switching

*For any* supported language selected in the frontend, the UI text should update to display in that language.

**Validates: Requirements 9.5**

### Property 36: Database Retry Logic

*For any* failed Place_Database query, the system should retry up to 3 times with exponential backoff before returning an error.

**Validates: Requirements 10.3**

### Property 37: Phone Number Retention Limit

*For any* phone number record in the system, if it is older than 30 days, it should be automatically deleted.

**Validates: Requirements 12.3**

### Property 38: Phone Number Anonymization in Logs

*For any* SMS_Query processed, the phone number in logs should be anonymized (hashed), not stored in plain text.

**Validates: Requirements 12.4**

### Property 39: API Key Authentication

*For any* programmatic API request without a valid API key, the system should return HTTP 401 Unauthorized.

**Validates: Requirements 12.5**

### Property 40: Spam Verification Detection

*For any* verification submission, if it matches spam patterns (duplicate content, excessive frequency, profanity), the system should reject it.

**Validates: Requirements 12.7**


## Error Handling

### Error Categories

**1. External Service Failures**

AWS Bedrock Unavailable:
```python
try:
    response = bedrock_client.invoke_model(...)
except ClientError as e:
    if e.response['Error']['Code'] == 'ServiceUnavailable':
        # Return cached response with staleness indicator
        cached_response = get_cached_ai_response(query)
        return {
            'response': cached_response,
            'warning': 'Using cached response due to service unavailability',
            'cached_at': cache_timestamp
        }
```

AWS Translate Failure:
```python
try:
    translated = translate_client.translate_text(...)
except ClientError as e:
    logger.error(f"Translation failed: {e}")
    return {
        'response': original_english_text,
        'warning': 'Translation unavailable, showing English version',
        'language': 'en'
    }
```

**2. Database Failures**

DynamoDB Query Failure with Retry:
```python
def query_with_retry(table, key, max_retries=3):
    """
    Query DynamoDB with exponential backoff retry
    """
    for attempt in range(max_retries):
        try:
            response = table.get_item(Key=key)
            return response['Item']
        except ClientError as e:
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt) * 0.1  # 0.1s, 0.2s, 0.4s
                time.sleep(wait_time)
                logger.warning(f"Retry {attempt + 1}/{max_retries} after {wait_time}s")
            else:
                logger.error(f"All retries exhausted: {e}")
                raise DatabaseUnavailableError("Temporary database issue, please try again")
```

Fallback to Cache:
```python
try:
    place_data = query_with_retry(places_table, place_id)
except DatabaseUnavailableError:
    # Return cached data with warning
    cached_data = redis_cache.get(f"place:{place_id}")
    if cached_data:
        return {
            'data': cached_data,
            'warning': 'Database temporarily unavailable, showing cached data',
            'cache_age': get_cache_age(cached_data)
        }
    else:
        raise ServiceUnavailableError("Service temporarily unavailable")
```

**3. Input Validation Errors**

Invalid SMS Query:
```python
def parse_sms_query(message_text):
    """
    Parse SMS message, return help text if unparseable
    """
    normalized = message_text.lower().strip()
    
    # Try to extract place name and query type
    place_name = extract_place_name(normalized)
    query_type = extract_query_type(normalized)
    
    if not place_name or not query_type:
        # Return help message
        return {
            'error': 'unparseable',
            'help_message': (
                "Format: [Place] [Query]\n"
                "Examples:\n"
                "- Siruvani safety\n"
                "- Ooty budget\n"
                "- Kodaikanal best time"
            )
        }
    
    return {
        'place_name': place_name,
        'query_type': query_type
    }
```

Invalid Verification Submission:
```python
def validate_verification(data):
    """
    Validate community verification submission
    """
    errors = []
    
    # Rating range check
    if not 0 <= data['user_rating'] <= 100:
        errors.append("Rating must be between 0 and 100")
    
    # Explanation requirement for large deviations
    ai_score = get_current_ai_score(data['place_id'])
    if abs(data['user_rating'] - ai_score) > 20:
        if len(data['explanation']) < 50:
            errors.append("Explanation required (min 50 characters) for ratings differing by >20 points")
    
    # Visit date validation
    try:
        visit_date = datetime.fromisoformat(data['visit_date'])
        if visit_date > datetime.now():
            errors.append("Visit date cannot be in the future")
    except ValueError:
        errors.append("Invalid visit date format")
    
    if errors:
        raise ValidationError(errors)
    
    return True
```

**4. Rate Limiting**

Rate Limit Exceeded Response:
```python
def handle_rate_limit_exceeded(user_id, retry_after=60):
    """
    Return rate limit error with retry information
    """
    return {
        'statusCode': 429,
        'headers': {
            'Retry-After': str(retry_after),
            'X-RateLimit-Limit': '100',
            'X-RateLimit-Remaining': '0',
            'X-RateLimit-Reset': str(int(time.time()) + retry_after)
        },
        'body': json.dumps({
            'error': 'rate_limit_exceeded',
            'message': f'Rate limit exceeded. Retry after {retry_after} seconds.',
            'retry_after': retry_after
        })
    }
```

**5. Network and Connectivity**

Frontend Offline Handling:
```javascript
// Detect offline state
window.addEventListener('offline', () => {
  showOfflineBanner();
  switchToCachedData();
});

window.addEventListener('online', () => {
  hideOfflineBanner();
  refreshDataFromServer();
});

// Service Worker cache fallback
self.addEventListener('fetch', (event) => {
  event.respondWith(
    fetch(event.request)
      .catch(() => {
        // Network failed, return cached version
        return caches.match(event.request);
      })
  );
});
```

### Error Response Format

All API errors follow consistent format:
```json
{
  "error": {
    "code": "database_unavailable",
    "message": "Service temporarily unavailable, please try again",
    "details": {
      "retry_after": 60,
      "support_contact": "support@pathseeker.com"
    }
  },
  "request_id": "uuid-v4-string",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

### Logging and Monitoring

Error Severity Levels:
- **CRITICAL**: Service completely down, requires immediate attention
- **ERROR**: Request failed, user impacted, but service operational
- **WARNING**: Degraded performance, fallback used
- **INFO**: Normal operation, informational logging

CloudWatch Alarms:
- Lambda error rate > 5% in 5 minutes → Alert
- DynamoDB throttling > 10 requests/min → Alert
- API Gateway 5xx errors > 1% → Alert
- Bedrock timeout rate > 10% → Warning


## Testing Strategy

### Dual Testing Approach

The Pathseeker system requires both unit testing and property-based testing for comprehensive coverage. These approaches are complementary:

- **Unit tests** verify specific examples, edge cases, and error conditions
- **Property tests** verify universal properties across all inputs through randomization
- Together they provide comprehensive coverage: unit tests catch concrete bugs, property tests verify general correctness

### Property-Based Testing

**Framework**: Use `hypothesis` for Python (Lambda functions) and `fast-check` for JavaScript (React frontend)

**Configuration**: Each property test must run minimum 100 iterations due to randomization

**Tagging**: Each property test must reference its design document property with a comment:
```python
# Feature: pathseeker, Property 1: Geographic Query Filtering
@given(state=text(), district=text())
def test_geographic_query_filtering(state, district):
    results = discovery_service.query_places(state, district)
    for place in results:
        assert place.state == state
        assert place.district == district
```

**Property Test Coverage**:
- Properties 1-40 from Correctness Properties section
- Each property maps to one property-based test
- Tests generate random inputs to verify universal properties

### Unit Testing

**Framework**: Use `pytest` for Python, `Jest` for JavaScript

**Focus Areas**:
- Specific examples demonstrating correct behavior
- Edge cases (empty inputs, boundary values, special characters)
- Error conditions (service failures, invalid inputs, timeouts)
- Integration points between components

**Balance**: Avoid writing too many unit tests. Property-based tests handle comprehensive input coverage. Unit tests should focus on:
- Concrete examples that illustrate requirements
- Edge cases not easily covered by property tests
- Error handling and fallback behavior
- Integration between components

### Test Organization

**Lambda Functions**:
```
tests/
├── unit/
│   ├── test_discovery_service.py
│   ├── test_sms_handler.py
│   ├── test_ai_chatbot.py
│   ├── test_score_computer.py
│   └── test_community_verifier.py
├── property/
│   ├── test_properties_discovery.py      # Properties 1-5
│   ├── test_properties_scoring.py        # Properties 6-11
│   ├── test_properties_translation.py    # Properties 12-13
│   ├── test_properties_sms.py            # Properties 14-19
│   ├── test_properties_chatbot.py        # Properties 20-24
│   ├── test_properties_verification.py   # Properties 25-30
│   └── test_properties_security.py       # Properties 31-40
└── integration/
    ├── test_sms_flow.py
    ├── test_chat_flow.py
    └── test_verification_flow.py
```

**Frontend**:
```
src/
├── components/
│   └── __tests__/
│       ├── MapContainer.test.jsx
│       ├── ComfortScore.test.jsx
│       ├── ChatWindow.test.jsx
│       └── VerificationForm.test.jsx
└── services/
    └── __tests__/
        ├── api.test.js
        └── api.properties.test.js
```

### Example Property Tests

**Property 1: Geographic Query Filtering**
```python
# Feature: pathseeker, Property 1: Geographic Query Filtering
from hypothesis import given, strategies as st

@given(
    state=st.text(min_size=1, max_size=50),
    district=st.text(min_size=1, max_size=50)
)
@settings(max_examples=100)
def test_geographic_query_filtering(state, district):
    """
    For any state and district query, all returned Hidden_Gems 
    should have matching state and district values.
    """
    results = discovery_service.query_places(state, district)
    
    for place in results:
        assert place.state == state, \
            f"Place {place.place_name} has state {place.state}, expected {state}"
        assert place.district == district, \
            f"Place {place.place_name} has district {place.district}, expected {district}"
```

**Property 5: Score Range Validity**
```python
# Feature: pathseeker, Property 5: Score Range Validity
@given(place_data=st.builds(Place))
@settings(max_examples=100)
def test_score_range_validity(place_data):
    """
    For any computed Travel_Comfort_Score, the score value 
    should be between 0 and 100 inclusive.
    """
    score = comfort_score_engine.compute_score(place_data)
    
    assert 0 <= score.score <= 100, \
        f"Score {score.score} is outside valid range [0, 100]"
```

**Property 9: Score Storage Round-Trip**
```python
# Feature: pathseeker, Property 9: Score Storage Round-Trip
@given(score=st.builds(ComfortScore))
@settings(max_examples=100)
def test_score_storage_round_trip(score):
    """
    For any computed Travel_Comfort_Score, storing it in the 
    Place_Database and then retrieving it should return an 
    equivalent score object.
    """
    # Store score
    place_database.store_score(score)
    
    # Retrieve score
    retrieved = place_database.get_score(score.place_id)
    
    # Verify equivalence
    assert retrieved.score == score.score
    assert retrieved.confidence_lower == score.confidence_lower
    assert retrieved.confidence_upper == score.confidence_upper
    assert retrieved.breakdown == score.breakdown
```

**Property 19: SMS Language Round-Trip**
```python
# Feature: pathseeker, Property 19: SMS Language Round-Trip
@given(
    message=st.text(min_size=10, max_size=100),
    language=st.sampled_from(['ta', 'hi', 'en'])
)
@settings(max_examples=100)
def test_sms_language_round_trip(message, language):
    """
    For any SMS_Query in a specific language, the response 
    should be delivered in the same language as the query.
    """
    # Simulate SMS with language
    query = create_sms_query(message, language)
    
    # Process query
    response = sms_gateway.handle_query(query)
    
    # Verify response language matches query language
    detected_response_lang = detect_language(response.text)
    assert detected_response_lang == language, \
        f"Response language {detected_response_lang} doesn't match query language {language}"
```

### Example Unit Tests

**Edge Case: Empty SMS Query**
```python
def test_empty_sms_query():
    """
    Test that empty SMS messages return help text
    """
    query = create_sms_query("", "en")
    response = sms_gateway.handle_query(query)
    
    assert "Format:" in response.text
    assert "Examples:" in response.text
```

**Error Condition: Database Unavailable**
```python
def test_database_unavailable_fallback():
    """
    Test that system returns cached data when database is unavailable
    """
    # Mock database failure
    with mock.patch.object(place_database, 'get_item', side_effect=ClientError):
        response = discovery_service.get_place("test_place_id")
        
        assert response['warning'] == 'Database temporarily unavailable, showing cached data'
        assert 'data' in response
```

**Integration: Complete SMS Flow**
```python
def test_complete_sms_flow():
    """
    Test end-to-end SMS query processing
    """
    # Send SMS query
    sms_body = "Siruvani safety"
    response = sms_handler.lambda_handler({
        'From': '+919876543210',
        'Body': sms_body
    }, None)
    
    # Verify response structure
    assert response['statusCode'] == 200
    assert 'Siruvani' in response['body']
    assert 'score' in response['body'].lower()
```

### Mocking Strategy

**AWS Services**:
```python
import boto3
from moto import mock_dynamodb, mock_s3

@mock_dynamodb
def test_with_mocked_dynamodb():
    # Create mock DynamoDB table
    dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
    table = dynamodb.create_table(
        TableName='places',
        KeySchema=[
            {'AttributeName': 'state', 'KeyType': 'HASH'},
            {'AttributeName': 'place_id', 'KeyType': 'RANGE'}
        ],
        AttributeDefinitions=[
            {'AttributeName': 'state', 'AttributeType': 'S'},
            {'AttributeName': 'place_id', 'AttributeType': 'S'}
        ]
    )
    
    # Run test with mocked table
    # ...
```

**External APIs**:
```python
from unittest.mock import patch, MagicMock

@patch('boto3.client')
def test_bedrock_integration(mock_boto_client):
    # Mock Bedrock response
    mock_bedrock = MagicMock()
    mock_bedrock.invoke_model.return_value = {
        'body': json.dumps({'response': 'Mocked AI response'})
    }
    mock_boto_client.return_value = mock_bedrock
    
    # Run test with mocked Bedrock
    # ...
```

### Continuous Integration

**GitHub Actions Workflow**:
```yaml
name: Test Suite

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
      - uses: actions/checkout@v2
      
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.11'
      
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install pytest hypothesis moto
      
      - name: Run unit tests
        run: pytest tests/unit/ -v
      
      - name: Run property tests
        run: pytest tests/property/ -v --hypothesis-show-statistics
      
      - name: Run integration tests
        run: pytest tests/integration/ -v
      
      - name: Generate coverage report
        run: pytest --cov=src --cov-report=xml
      
      - name: Upload coverage
        uses: codecov/codecov-action@v2
```

### Test Coverage Goals

- **Unit Test Coverage**: Minimum 80% line coverage
- **Property Test Coverage**: All 40 correctness properties implemented
- **Integration Test Coverage**: All major user flows (SMS, chat, verification)
- **Critical Paths**: 100% coverage for security, payment, and data integrity code

