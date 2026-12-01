"""모델 추론 없이 VACE 조건 텐서와 제작자 Flow 스케줄을 검사한다."""
import unittest
try:
    import torch
    from diffusers import FlowMatchEulerDiscreteScheduler
except ImportError:
    torch = None


@unittest.skipIf(torch is None, '모델 .venv에서 실행하는 텐서 계약 검사')
class VaceSamplingContractTests(unittest.TestCase):
    def test_official_flow_boundary_and_continuous_stage_schedule(self):
        for current_step_count in (2,20,50):
            current_flow_scheduler=FlowMatchEulerDiscreteScheduler(num_train_timesteps=1000,shift=12,use_dynamic_shifting=False)
            current_flow_scheduler.set_timesteps(current_step_count)
            current_sigma_values=current_flow_scheduler.sigmas
            self.assertTrue(torch.equal(current_flow_scheduler.timesteps >= 875, current_sigma_values[:-1] >= .875))
            current_switch_index=int((current_flow_scheduler.timesteps >= 875).sum())
            self.assertGreater(current_switch_index,0)
            self.assertLess(current_switch_index,current_step_count)
            self.assertTrue(torch.all(current_flow_scheduler.timesteps[:current_switch_index]>=875))
            self.assertTrue(torch.all(current_flow_scheduler.timesteps[current_switch_index:]<875))
            self.assertEqual(len(current_sigma_values),current_step_count+1)
            self.assertEqual(float(current_sigma_values[-1]),0)
            self.assertTrue(torch.all(current_sigma_values[:-1]>current_sigma_values[1:]))
