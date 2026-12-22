import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from model import QuestionQueue, approval_question, compact_title, mode_for, palette, normal_choices, GREEN, BLACK
from bridge import format_permission, question_display_approved, TOOL, INSTALLED_BRIDGE
from preferences import Preferences, device_order, display_index


class StateTests(unittest.TestCase):
    def test_state_priority(self):
        state={'connected':True,'threads':[{'state':'done'},{'state':'working'}]}
        self.assertEqual(mode_for(state,None),'working')
        self.assertEqual(mode_for(state,{'id':'one'}),'question')
        state['threads'].pop()
        self.assertEqual(mode_for(state,None),'done')
        state['threads'].clear()
        self.assertEqual(mode_for(state,None),'idle')

    def test_palette(self):
        for tick in range(3):
            colors,brightness=palette('idle',tick)
            self.assertEqual(colors[tick],GREEN)
            self.assertEqual(colors.count(BLACK),2)
        a=palette('working',0,rng=random.Random(1))
        self.assertEqual(len(a[0]),3)
        self.assertEqual(len(a[1]),3)
        self.assertGreater(len(set(a[1])),1)

    def test_queue_exact_id_and_persistent_hold(self):
        queue=QuestionQueue()
        question=approval_question('Demo','No real action')
        question['choices'][0]['persistent']=True
        first=queue.enqueue(question)
        second=queue.enqueue(question)
        self.assertFalse(queue.answer(second,'approve',held_ms=2000))
        self.assertFalse(queue.answer(first,'approve',held_ms=1499))
        self.assertTrue(queue.answer(first,'approve',held_ms=1500))
        self.assertFalse(queue.answer(first,'approve',held_ms=2000))
        self.assertEqual(queue.poll(first),{'status':'answered','answer':{'choice':'approve'}})
        self.assertEqual(queue.current()['id'],second)
        queue.cancel(second)
        self.assertIsNone(queue.current())

    def test_expired_request_not_answerable(self):
        queue=QuestionQueue()
        request=queue.enqueue(approval_question('Demo','No real action'))
        queue.requests[request]['expires']=0
        self.assertFalse(queue.answer(request,'approve'))
        self.assertEqual(queue.poll(request),{'status':'expired'})

    def test_compact_session_title(self):
        url = 'https://example.test/path?' + 'x' * 600
        title = compact_title('בדיקת מקלדת חיצונית [' + url + '](' + url + ')')
        self.assertNotIn('https:', title)
        self.assertLessEqual(len(title), 90)
        self.assertIn('מקלדת', title)
        self.assertEqual(compact_title('# Files mentioned by the user:\nfile.pdf\n## My request:\nבדוק את המסמך'), 'בדוק את המסמך')

    def test_friendly_permission_preserves_details(self):
        event = {'tool_name': 'mcp__codex_pad__ask', 'cwd': '/project/external keyboard',
                 'tool_input': {'title': 'תאורה', 'question': 'האם הנורות דולקות?', 'options': [{'label': 'כן'}]}}
        question = format_permission(event)
        self.assertEqual(question['prompt'], 'האם הנורות דולקות?')
        self.assertEqual(question['title'], 'הצגת שאלה מקודקס')
        self.assertEqual(question['project'], 'external keyboard')
        self.assertIn('mcp__codex_pad__ask', question['detail'])
        self.assertNotIn('mcp__codex_pad__ask', question['title'])
        self.assertTrue(TOOL['annotations']['readOnlyHint'])

    def test_english_permissions(self):
        event = {'tool_name': 'exec_command', 'tool_input': {'justification': 'Read the file'}}
        question = format_permission(event, 'en')
        self.assertEqual(question['title'], 'Run a command')
        self.assertEqual(question['prompt'], 'Read the file')
        self.assertEqual([choice['label'] for choice in question['choices']],
                         ['Approve once', 'Decide in Codex', 'Deny'])

    def test_orientation_keeps_led_and_choice_positions_in_sync(self):
        choices = normal_choices([{'label': 'Yes', 'semantic': 'approve'},
                                  {'label': 'Maybe'}, {'label': 'No', 'semantic': 'deny'}])
        colors, levels = palette('question', 0, {'choices': choices})
        for orientation in ('left', 'right'):
            device_colors = device_order(colors, orientation)
            device_levels = device_order(levels, orientation)
            for device_index, color in enumerate(device_colors):
                displayed = display_index(device_index, orientation)
                self.assertEqual(color, choices[displayed]['color'])
                self.assertEqual(device_levels[device_index], levels[displayed])
        self.assertEqual(device_order(colors, 'left'), list(reversed(colors)))
        self.assertEqual(display_index(2, 'left'), 0)
        self.assertEqual(display_index(0, 'right'), 0)

    def test_preferences_persist_and_validate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            preferences = Preferences(path)
            self.assertEqual(preferences.snapshot(), {'orientation': 'left', 'language': 'he'})
            preferences.update({'language': 'en', 'orientation': 'right'})
            self.assertEqual(Preferences(path).snapshot(), {'language': 'en', 'orientation': 'right'})
            with self.assertRaises(ValueError):
                preferences.update({'orientation': 'invalid'})
            self.assertEqual(Preferences(path).snapshot(), preferences.snapshot())

    def test_permission_exception_is_only_the_preapproved_local_ask_tool(self):
        config = f'''[mcp_servers.codex-pad]
command = "/usr/bin/python3"
args = ["{INSTALLED_BRIDGE}"]

[mcp_servers.codex-pad.tools.ask]
approval_mode = "approve"
'''
        event = {'tool_name': 'mcp__codex_pad__ask', 'tool_input': {'question': 'Ready?', 'options': []}}
        self.assertTrue(question_display_approved(event, config))
        self.assertFalse(question_display_approved(dict(event, tool_name='mcp__codex_pad__other'), config))
        self.assertFalse(question_display_approved(dict(event, tool_name='exec_command'), config))
        self.assertFalse(question_display_approved(event, config.replace('"approve"', '"prompt"')))
        self.assertFalse(question_display_approved(event, config.replace(INSTALLED_BRIDGE, '/tmp/other.py')))

if __name__=='__main__':
    unittest.main()
