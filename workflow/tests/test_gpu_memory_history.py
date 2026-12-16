import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from workflow.common import gpu_memory_history as memory

class MemoryHistoryTests(unittest.TestCase):
    def test_deleted_fl2va_job_is_excluded_before_prune_and_removed_from_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(memory, 'FL2VA_JOB_DIRECTORY', root), patch.object(memory, 'MEMORY_HISTORY_DIRECTORY', root / 'metrics'):
                for job, peak in [('removed', 9000), ('kept', 7000)]:
                    (root / job).mkdir()
                    memory.save_memory_observation('minimax-h3-i2v', root / job, peak, 2, 'completed', command_identity_name='worker.py')
                memory.save_memory_observation('dwpose', 'removed', 8000, 2, 'completed')
                (root / 'removed').rmdir()
                estimate = memory.estimate_required_memory('minimax-h3-i2v', 81920, 'worker.py')
                self.assertEqual((estimate['samples'], estimate['required_memory_mib']), (1, 7000))
                self.assertEqual(memory.prune_deleted_fl2va_observations(), 1)
                summary = json.loads((root / 'metrics/summary.json').read_text())
                self.assertEqual([r['job_id'] for r in summary['minimax-h3-i2v:worker.py']['runs']], ['kept'])
                self.assertEqual(summary['dwpose']['usable_runs'], 1)
                self.assertEqual(memory.prune_deleted_fl2va_observations(), 0)


    def test_translation_reserves_verifier_memory_despite_old_history(self):
        with tempfile.TemporaryDirectory() as current_directory_name, patch.object(memory, 'MEMORY_HISTORY_DIRECTORY', Path(current_directory_name)):
            memory.save_memory_observation('prompt-translation', 'old', 8500, 2, 'completed', command_identity_name='worker.py')
            self.assertEqual(memory.estimate_required_memory('prompt-translation', 16384, 'worker.py')['required_memory_mib'], 16384)

    def test_writer_embedding_observation_preserves_generation_floor(self):
        with tempfile.TemporaryDirectory() as current_directory_name, patch.object(memory,'MEMORY_HISTORY_DIRECTORY',Path(current_directory_name)):
            memory.save_memory_observation('writer-agent','learn',2048,2,'completed',command_identity_name='generators.writer_agent.jobs')
            current_estimate_record=memory.estimate_required_memory('writer-agent',16384,'generators.writer_agent.jobs')
            self.assertEqual(current_estimate_record['observed_peak_mib'],2048)
            self.assertEqual(current_estimate_record['required_memory_mib'],16384)
    def test_resident_audio_does_not_reuse_offload_observations(self):
        with tempfile.TemporaryDirectory() as current_directory_name, patch.object(memory, 'MEMORY_HISTORY_DIRECTORY', Path(current_directory_name)):
            memory.save_memory_observation('music-heartmula', 'old', 7000, 3, 'completed', command_identity_name='python')
            current_profile_name = memory.identify_execution_command(['python', '-u', 'generators/music/worker.py', '--service', 'music-heartmula'])
            current_estimate_record = memory.estimate_required_memory('music-heartmula', 20000, current_profile_name)
            self.assertEqual(current_estimate_record['samples'], 0)
            self.assertEqual(current_estimate_record['required_memory_mib'], 20000)

    def test_recent_twenty_and_summary_refresh_per_service(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(memory,'MEMORY_HISTORY_DIRECTORY',Path(directory)):
            for index in range(22):
                memory.save_memory_observation('momask',f'job-{index}',1000+index,2,'completed')
            memory.save_memory_observation('anny','another',3000,2,'completed')
            records=memory.load_recent_observations('momask')
            self.assertEqual(len(records),20)
            self.assertEqual(records[-1][1]['job_id'],'job-2')
            summary=json.loads((Path(directory)/'summary.json').read_text())
            self.assertEqual(summary['momask']['retained_runs'],20)
            self.assertEqual(summary['anny']['retained_runs'],1)
            self.assertEqual(memory.estimate_required_memory('momask',4096)['required_memory_mib'],1021)

    def test_failed_or_unmeasured_samples_do_not_lower_or_inflate_estimate(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(memory,'MEMORY_HISTORY_DIRECTORY',Path(directory)):
            memory.save_memory_observation('image','good',8000,3,'completed')
            memory.save_memory_observation('image','failed',30000,3,'failed')
            memory.save_memory_observation('image','error',40000,3,'completed','query failed')
            estimate=memory.estimate_required_memory('image',6144)
            self.assertEqual(estimate['samples'],1)
            self.assertEqual(estimate['required_memory_mib'],8000)

    def test_command_histories_are_retained_independently(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(memory,'MEMORY_HISTORY_DIRECTORY',Path(directory)):
            for index in range(22):
                memory.save_memory_observation('image',f'job-{index}',8000,2,'completed',command_identity_name='first.py')
            memory.save_memory_observation('image','other',12000,2,'completed',command_identity_name='second.py')
            self.assertEqual(len(memory.load_recent_observations('image','first.py')),20)
            self.assertEqual(len(memory.load_recent_observations('image','second.py')),1)
            self.assertEqual(memory.estimate_required_memory('image',6144,'first.py')['observed_peak_mib'],8000)
            self.assertEqual(memory.identify_execution_command(['python','/repo/first.py','--job','one']),'first.py')


    def test_image_profiles_keep_twenty_samples_independently(self):
        with tempfile.TemporaryDirectory() as temporary_directory_value,patch.object(memory,'MEMORY_HISTORY_DIRECTORY',Path(temporary_directory_value)):
            for sample_index_value in range(22):
                memory.save_memory_observation('image',f'large-{sample_index_value}',6202,2,'completed',command_identity_name='run_qwen_21_reference.py:1280x1280:steps=4:references=0')
            memory.save_memory_observation('image','small',4500,2,'completed',command_identity_name='run_qwen_21_reference.py:1024x1024:steps=4:references=0')
            self.assertEqual(len(memory.load_recent_observations('image','run_qwen_21_reference.py:1280x1280:steps=4:references=0')),20)
            self.assertEqual(len(memory.load_recent_observations('image','run_qwen_21_reference.py:1024x1024:steps=4:references=0')),1)
