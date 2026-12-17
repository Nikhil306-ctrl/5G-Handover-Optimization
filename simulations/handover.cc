#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/mobility-module.h"
#include "ns3/internet-module.h"
#include "ns3/nr-module.h"
#include "ns3/antenna-module.h"
#include "ns3/propagation-module.h"

#include <iostream>

using namespace ns3;

static Time startTime;
static int completed = 0;

void HandoverStart(uint64_t imsi, uint16_t cellId,
                   uint16_t rnti, uint16_t targetCellId)
{
    startTime = Simulator::Now();

    std::cout << "\nHANDOVER STARTED\n"
              << "Time: " << startTime.GetSeconds() << " s\n"
              << "User: " << imsi << "\n"
              << "Source Cell: " << cellId << "\n"
              << "Target Cell: " << targetCellId << "\n";
}

void HandoverEnd(uint64_t imsi, uint16_t cellId,
                 uint16_t rnti)
{
    double delay =
        (Simulator::Now() - startTime).GetSeconds() * 1000;

    completed++;

    std::cout << "\nHANDOVER SUCCESSFUL\n"
              << "Connected Cell: " << cellId << "\n"
              << "Handover Delay: " << delay << " ms\n";
}

int main(int argc, char* argv[])
{
    RngSeedManager::SetSeed(1);
    RngSeedManager::SetRun(1);

    Config::SetDefault("ns3::NrGnbPhy::TxPower",
                       DoubleValue(20));

    Config::SetDefault("ns3::NrUePhy::EnableUplinkPowerControl",
                       BooleanValue(false));

    auto nrHelper = CreateObject<NrHelper>();
    auto epcHelper = CreateObject<NrPointToPointEpcHelper>();

    nrHelper->SetEpcHelper(epcHelper);
    nrHelper->SetAttribute("UseIdealRrc", BooleanValue(true));

    nrHelper->SetHandoverAlgorithmType(
        "ns3::NrA3RsrpHandoverAlgorithm");

    nrHelper->SetHandoverAlgorithmAttribute(
        "Hysteresis", DoubleValue(1.5));

    nrHelper->SetHandoverAlgorithmAttribute(
        "TimeToTrigger", TimeValue(MilliSeconds(128)));

    NodeContainer gnbNodes;
    gnbNodes.Create(2);

    NodeContainer ueNodes;
    ueNodes.Create(1);

    auto positions = CreateObject<ListPositionAllocator>();

    positions->Add(Vector(0, 0, 10));
    positions->Add(Vector(500, 0, 10));

    MobilityHelper towerMobility;
    towerMobility.SetPositionAllocator(positions);

    towerMobility.SetMobilityModel(
        "ns3::ConstantPositionMobilityModel");

    towerMobility.Install(gnbNodes);

    MobilityHelper userMobility;

    userMobility.SetMobilityModel(
        "ns3::ConstantVelocityMobilityModel");

    userMobility.Install(ueNodes);

    auto mobile = ueNodes.Get(0)
        ->GetObject<ConstantVelocityMobilityModel>();

    mobile->SetPosition(Vector(20, 0, 1.5));
    mobile->SetVelocity(Vector(30, 0, 0));

    nrHelper->SetUeAntennaTypeId(
        IsotropicAntennaModel::GetTypeId().GetName());

    nrHelper->SetGnbAntennaTypeId(
        IsotropicAntennaModel::GetTypeId().GetName());

    auto channel = CreateObject<NrChannelHelper>();

    channel->ConfigurePropagationFactory(
        FriisPropagationLossModel::GetTypeId());

    CcBwpCreator creator;

    CcBwpCreator::SimpleOperationBandConf bandConfig(
        2.8e9, 10e6, static_cast<uint8_t>(1));

    auto band = creator.CreateOperationBandContiguousCc(
        bandConfig);

    channel->AssignChannelsToBands({band});

    auto bwps = CcBwpCreator::GetAllBwps({band});

    auto gnbDevices = nrHelper->InstallGnbDevice(
        gnbNodes, bwps);

    auto ueDevices = nrHelper->InstallUeDevice(
        ueNodes, bwps);

    InternetStackHelper internet;
    internet.Install(ueNodes);

    epcHelper->AssignUeIpv4Address(ueDevices);

    nrHelper->AddX2Interface(gnbNodes);

    auto rrc = ueDevices.Get(0)
        ->GetObject<NrUeNetDevice>()->GetRrc();

    bool startConnected = rrc->TraceConnectWithoutContext(
        "HandoverStart", MakeCallback(&HandoverStart));

    bool endConnected = rrc->TraceConnectWithoutContext(
        "HandoverEndOk", MakeCallback(&HandoverEnd));

    if (!startConnected || !endConnected)
    {
        std::cerr << "Failed to connect handover traces\n";
        return 1;
    }

    nrHelper->AttachToGnb(
        ueDevices.Get(0), gnbDevices.Get(0));

    std::cout << "\n===== 5G HANDOVER SIMULATION =====\n";
    std::cout << "Base Stations: 2\n";
    std::cout << "Mobile Users: 1\n";
    std::cout << "Speed: 108 km/h\n";
    std::cout << "Algorithm: A3-RSRP\n";
    std::cout << "Simulation started...\n";

    Simulator::Stop(Seconds(15));
    Simulator::Run();

    std::cout << "\n===== RESULTS =====\n";
    std::cout << "Successful Handovers: "
              << completed << "\n";

    Simulator::Destroy();

    return 0;
}
