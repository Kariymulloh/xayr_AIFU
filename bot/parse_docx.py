import zipfile
import xml.etree.ElementTree as ET
import json
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

docx_path = r"c:\Users\User\Desktop\bot\matematik_test_500.docx"
NAMESPACE = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

def parse_docx():
    with zipfile.ZipFile(docx_path) as z:
        doc_xml = z.read("word/document.xml")
        root = ET.fromstring(doc_xml)
        
        paragraphs = root.findall('.//w:p', NAMESPACE)
        
        parsed_paragraphs = []
        for i, p in enumerate(paragraphs):
            # Extract text and check if any run has highlight = green
            text_parts = []
            has_green_highlight = False
            
            for r in p.findall('.//w:r', NAMESPACE):
                text_elem = r.find('w:t', NAMESPACE)
                text = text_elem.text if text_elem is not None else ""
                
                # Check for green highlight
                rPr = r.find('w:rPr', NAMESPACE)
                if rPr is not None:
                    highlight = rPr.find('w:highlight', NAMESPACE)
                    if highlight is not None:
                        val = highlight.attrib.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val')
                        if val == 'green':
                            has_green_highlight = True
                
                if text:
                    text_parts.append(text)
            
            p_text = "".join(text_parts).strip()
            parsed_paragraphs.append({
                "index": i,
                "text": p_text,
                "has_green": has_green_highlight
            })
            
    # Now, let's group them into questions.
    # A question typically starts with a number followed by a dot, e.g. "1. Hisoblang..."
    # Followed by 4 option paragraphs (typically starting with A), B), C), D) or A., B., C., D.)
    questions = []
    current_q = None
    
    # We will iterate through paragraphs. If a paragraph looks like a question, we start a new question.
    # If it looks like an option, we add it to the current question options.
    for p in parsed_paragraphs:
        text = p["text"]
        if not text:
            continue
        
        # Check if it is a question, e.g. starts with digits followed by dot/parenthesis
        q_match = re.match(r'^(\d+)\.\s*(.*)', text)
        if q_match:
            if current_q:
                questions.append(current_q)
            current_q = {
                "id": int(q_match.group(1)),
                "question": q_match.group(2).strip(),
                "options": [],
                "correct_option_index": None
            }
            continue
        
        # Check if it is an option: e.g. starts with A), B), C), D) or A., B., C., D.
        opt_match = re.match(r'^([A-Da-d])[\)\.]\s*(.*)', text)
        if opt_match and current_q:
            opt_letter = opt_match.group(1).upper()
            opt_text = opt_match.group(2).strip()
            
            current_q["options"].append(opt_text)
            if p["has_green"]:
                current_q["correct_option_index"] = len(current_q["options"]) - 1
            continue
            
        # If it's a paragraph that is not a question or option, but we have a current question and no options yet,
        # it might be part of the question text (e.g. multi-line question)
        if current_q and len(current_q["options"]) == 0:
            current_q["question"] += "\n" + text

    if current_q:
        questions.append(current_q)
        
    print(f"Total questions grouped: {len(questions)}")
    
    # Let's validate the parsed questions
    anomalies = []
    for q in questions:
        if len(q["options"]) != 4:
            anomalies.append(f"Q{q['id']} has {len(q['options'])} options instead of 4: {q['options']}")
        if q["correct_option_index"] is None:
            anomalies.append(f"Q{q['id']} has no correct option selected")
            
    if anomalies:
        print("\nAnomalies found:")
        for a in anomalies[:20]:
            print(f"  {a}")
        print(f"Total anomalies: {len(anomalies)}")
    else:
        print("\nNo anomalies found! All questions parsed perfectly.")
        
    # Write to JSON
    with open("questions.json", "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)
    print("\nSaved questions to questions.json")

if __name__ == "__main__":
    parse_docx()
