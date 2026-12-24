import { Notice, PageHeader } from '../../components/common';
import { MachineRegistrationPanel } from '../../components/device/MachineRegistrationPanel';
import { useWorkspace } from '../../workspace';

export function AddSystemPage() {
  const { canManage } = useWorkspace();
  return (
    <div className="max-w-3xl">
      <PageHeader title="Add a machine" description="Register it to get a private code, then start the agent with that code." />
      {canManage ? <div className="panel p-4 sm:p-6"><MachineRegistrationPanel /></div> : <Notice tone="warning">Only workspace admins can add machines.</Notice>}
    </div>
  );
}
