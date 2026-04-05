"""
Resume Parser with AI Analysis - Extracts structured data using Groq
"""

from pathlib import Path
from groq import Groq


class ResumeParser:
    """Extract text from resume and analyze with AI."""

    def __init__(self, api_key: str = None):
        import os
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not set. Please configure it in .env")
        self.client = Groq(api_key=self.api_key)

    def extract_text(self, file_path: str) -> tuple[str, list[str]]:
        """Extract text and embedded links from PDF or DOCX resume."""
        path = Path(file_path)
        links = []

        if path.suffix.lower() == '.pdf':
            from PyPDF2 import PdfReader
            reader = PdfReader(file_path)
            text = '\n'.join([page.extract_text() or '' for page in reader.pages])
            
            # Extract PDF annotations (links)
            for page in reader.pages:
                if '/Annots' in page:
                    for annot in page['/Annots']:
                        try:
                            uri = annot.get_object().get('/A', {}).get('/URI')
                            if uri:
                                links.append(str(uri))
                        except:
                            pass

        elif path.suffix.lower() in ['.docx', '.doc']:
            from docx import Document
            import re
            doc = Document(file_path)
            text = '\n'.join([para.text for para in doc.paragraphs])
            
            # Extract hyperlinks from DOCX XML
            for rel in doc.part.rels.values():
                if "hyperlink" in rel.reltype:
                    links.append(rel.target_ref)
            
            # Also extract URLs from text
            url_pattern = r'https?://[^\s<>"]+|www\.[^\s<>"]+'
            links.extend(re.findall(url_pattern, text))

        else:
            raise ValueError(f"Unsupported file type: {path.suffix}. Use PDF or DOCX.")

        # Remove duplicates
        links = list(set(links))
        return text, links

    def parse(self, file_path: str) -> dict:
        """
        Parse resume and extract structured data using AI.

        Returns:
            Dict with all resume fields
        """
        text, extracted_links = self.extract_text(file_path)

        prompt = f"""Extract ALL fields from this resume as valid JSON.

Fields:
- name: string
- email: string
- phone: string
- role: string
- intro: string
- location: string (city where user is based)
- work_experience: array of objects with {{title, company, duration, description}}
- projects: array of objects with {{name, description, technologies: array}}
- skills: array of strings
- certifications: array of strings
- education: array of objects with {{degree, institution, year}}
- languages: array of strings
- links: array of ALL URLs found in resume - {extracted_links}

Return ONLY JSON, no markdown, no explanations.

Resume:
{text}"""

        response = self.client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=1,
            max_completion_tokens=3000,
            top_p=1,
            stream=False
        )

        import json
        import re
        try:
            content = response.choices[0].message.content
            # Extract JSON from response (handle markdown code blocks)
            json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group(1))
            else:
                result = json.loads(content)
            return result
        except json.JSONDecodeError as e:
            return {
                "error": f"Failed to parse AI response: {e}",
                "raw_response": response.choices[0].message.content,
                "raw_text": text
            }


def parse_resume(file_path: str, api_key: str = None, generate_queries: bool = True) -> dict:
    """Quick parse a resume file and generate job search queries."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    
    # Direct import to avoid __init__.py chain
    sys.path.insert(0, str(Path(__file__).parent))
    from job_query_generator import JobQueryGenerator

    parser = ResumeParser(api_key)
    parsed = parser.parse(file_path)

    if generate_queries and 'error' not in parsed:
        query_gen = JobQueryGenerator(api_key)
        email = parsed.get('email', '')
        experience = query_gen._calculate_experience(parsed.get('work_experience', []))
        parsed['experience'] = experience

        # Check if already exists
        if email:
            existing = query_gen.get_user_by_email(email)
            if existing:
                parsed['search_queries'] = existing['search_queries']
                parsed['user_id'] = existing['id']
                return parsed

        # Generate and save
        queries = query_gen.generate_queries(parsed)
        query_gen.save_user(parsed, queries)
        parsed['search_queries'] = queries

    return parsed


if __name__ == '__main__':
    import sys
    import json
    from datetime import datetime

    if len(sys.argv) < 2:
        print("Usage: python resume_parser.py <resume.pdf or resume.docx>")
        sys.exit(1)

    result = parse_resume(sys.argv[1])
    
    # Save to JSON file so frontend can load it
    data_dir = Path(__file__).parent.parent.parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = data_dir / f"resume_{timestamp}.json"
    output_file.write_text(json.dumps(result, indent=2))
    
    print(f"Resume saved to: {output_file}")
    print(json.dumps(result, indent=2))
