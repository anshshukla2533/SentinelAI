import { PageHeader } from '../../components/common';
import { MachineRegistrationPanel } from '../../components/device/MachineRegistrationPanel';

export function AddSystemPage() {
  return (
    <div className="max-w-3xl">
      <PageHeader title="Add a machine" description="Register it to get a private code, then start the agent with that code." />
      <div className="panel p-4 sm:p-6"><MachineRegistrationPanel /></div>
    </div>
  );
}
