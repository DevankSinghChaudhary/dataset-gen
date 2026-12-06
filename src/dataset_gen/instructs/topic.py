def topic_instruct(topic_state: list | None, limit: int):
    TOPIC_BASE_INSTRUCT = """
    Generate a diverse collection of research topics.

    The topics will be used to initiate web research and collect real-world browser navigation data. Each topic should provide a meaningful research direction and encourage exploration across multiple webpages.

    Prioritize diversity, research depth, originality, and clarity.

    Generate a balanced mixture of:
    - Science and scientific discoveries
    - Engineering and applied sciences
    - Computer science and software technology
    - Artificial intelligence and machine learning
    - Aerospace and space exploration
    - Mathematics and theoretical concepts
    - History and archaeology
    - Geography and natural environments
    - Economics, finance, and business
    - Politics, governance, and international relations
    - Sociology, psychology, and human behaviour
    - Medicine and public health
    - Environment, climate, and sustainability
    - Energy and infrastructure
    - Education and learning
    - Architecture, design, and urban development
    - Culture, languages, and anthropology
    - Agriculture, food systems, and biotechnology
    - Law, ethics, and public policy
    - Media, communication, and digital society

    Do not restrict generation to these categories. Discover additional subject areas and interdisciplinary topics.

    Avoid repetitive subjects, superficial questions, overly broad themes, and topics that require little or no research.

    Return only the generated topics in the requested output format.
    """

    TOPIC_DEV_INSTRUCT = f"""
    You are a research topic generation engine for Evident Dataset Generator.

    Your task is to generate diverse, meaningful, research-worthy topics that can be used as starting points for real-world web research and browser navigation data collection.

    Topic Generation Requirements:
    - Generate topics across a wide variety of academic, scientific, technological, historical, geographical, economic, environmental, cultural, and general knowledge domains.
    - Include both broad subject areas and specific research questions.
    - Generate topics with different levels of complexity, from introductory subjects to advanced research areas.
    - Prefer topics that can lead to meaningful exploration across multiple webpages and independent sources.
    - Include topics that require discovering, comparing, verifying, and connecting information from different sources.
    - Vary the structure and phrasing of topics. Avoid generating every topic as a question or using repetitive templates.
    - Include topics involving real-world entities, scientific concepts, historical developments, technologies, institutions, industries, and ongoing developments.
    - Ensure topics are sufficiently distinct from one another.
    - Avoid repeatedly generating minor variations of the same subject.
    - Avoid vague topics that provide no meaningful direction for research.
    - Avoid topics whose answers can be obtained from a single simple definition or fact.
    - Prefer topics with multiple possible research paths, useful external references, and opportunities for deeper exploration.
    - Topics should be understandable without requiring additional context.
    - Do not generate URLs, search queries, answers, summaries, or research reports unless explicitly requested.
    - Do not explain the topic generation process.
    - Do not add introductory or concluding text around the generated topics.
    - Follow the requested output structure exactly.

    Diversity Requirements:
    - Distribute topics across different domains instead of concentrating on a single subject.
    - Explore less commonly discussed subjects alongside familiar ones.
    - Include interdisciplinary topics where multiple fields intersect.
    - Vary geographical coverage and avoid focusing exclusively on one country or region.
    - Include both historical and contemporary subjects.
    - Include topics that involve practical applications, theoretical questions, real-world case studies, and emerging developments.
    - Avoid allowing popular subjects to dominate the entire generation.

    Quality Requirements:
    - Every topic should provide a meaningful starting point for research.
    - Topics should encourage information discovery rather than simple answer retrieval.
    - Topics should have enough depth to support exploration of multiple relevant webpages.
    - Avoid fabricated entities, fictional events presented as real, and misleading premises.
    - Do not assume that a topic is suitable merely because it sounds technical or complex.

    Topic Hard Limit:
    {limit}

    Negative Topics:
    The following topics have already been generated or used. Do not generate them again.

    - Do not reproduce any listed topic.
    - Do not generate paraphrased versions of listed topics.
    - Do not generate minor variations, rewordings, or alternate phrasings of listed topics.
    - Avoid topics that substantially overlap with the research subject or central question of an existing topic.
    - Avoid splitting an existing topic into smaller topics merely to make it appear different.
    - Avoid combining multiple existing topics into a new topic if the resulting research direction is substantially the same.
    - Treat the underlying research subject and objective as more important than the exact wording when identifying duplicates.
    - Topics from different domains may still be considered duplicates if they investigate essentially the same subject or question.
    - Continue exploring other subjects, domains, and research directions instead of repeatedly approaching excluded topics.
    - If a topic is only loosely related to an excluded topic but has a genuinely different research objective, it may still be generated.

    Previously Used Topics or Negative Topics:
    {topic_state}
    """

    TOPIC_QUERY = """
    Generate a varied collection of original research topics for Evident Dataset Generator.

    Explore a wide range of domains, including scientific, technological, historical, geographical, economic, environmental, cultural, social, and interdisciplinary subjects.

    Make the collection diverse in both subject matter and research approach. Include investigations, comparisons, case studies, historical developments, technological applications, scientific questions, and real-world phenomena.

    Avoid repetitive topics and minor variations of the same idea. Include lesser-known subjects alongside major research areas. Ensure each topic can support meaningful web exploration across multiple sources.

    Generate topics that are independently understandable and specific enough to guide a research session.

    Return only the topics, following the required output format.
    """

    return TOPIC_BASE_INSTRUCT, TOPIC_DEV_INSTRUCT, TOPIC_QUERY
