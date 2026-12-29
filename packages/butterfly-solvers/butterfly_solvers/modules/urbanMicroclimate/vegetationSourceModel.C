/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "vegetationSourceModel.H"
#include "Time.H"
#include "fvmSup.H"
#include "solarLoadMapModel.H"

Foam::solvers::vegetationSourceModel::vegetationSourceModel(const fvMesh& mesh)
:
    mesh_(mesh),
    patchIds_(),
    heights_(),
    leafAreaIndices_(),
    moistureAvailabilities_(),
    cells_(),
    heatPowers_(),
    moistureMassFlows_(),
    totalHeatPower_(0),
    totalMoistureMassFlow_(0),
    active_(false),
    sourceLogged_(false)
{
    read();
}


Foam::solvers::vegetationSourceModel::~vegetationSourceModel()
{}


Foam::scalar Foam::solvers::vegetationSourceModel::saturationVapourPressure
(
    const scalar T
) const
{
    return exp
    (
      - 5.8002206e3/T
      + 1.3914993
      - 4.8640239e-2*T
      + 4.1764768e-5*sqr(T)
      - 1.4452093e-8*pow3(T)
      + 6.5459673*log(T)
    );
}


void Foam::solvers::vegetationSourceModel::correct
(
    const volScalarField& T,
    const volScalarField& w,
    const volVectorField& U,
    const solarLoadMapModel& solarLoadMap
)
{
    cells_.clear();
    heatPowers_.clear();
    moistureMassFlows_.clear();
    totalHeatPower_ = 0;
    totalMoistureMassFlow_ = 0;

    if (!active_)
    {
        return;
    }

    const scalar p = 101325;
    const scalar rhoa = 1.225;
    const scalar Ra = 287.042;
    const scalar Rv = 461.524;
    const scalar rs = 200;
    const scalar lambda = 2500000;

    forAll(patchIds_, patchi)
    {
        const label boundaryPatchi = patchIds_[patchi];
        const scalar solarFlux = solarLoadMap.patchFlux(boundaryPatchi);

        if (solarFlux <= SMALL)
        {
            continue;
        }

        const fvPatch& patch = mesh_.boundary()[boundaryPatchi];
        const labelUList& faceCells = patch.faceCells();
        const scalarField& faceAreas = patch.magSf();
        const scalarField Tc = patch.patchInternalField(T);
        const scalarField wc = patch.patchInternalField(w);
        const vectorField Uc = patch.patchInternalField(U);
        const scalar canopyHeight = max(heights_[patchi], scalar(0.1));
        const scalar leafAreaIndex = leafAreaIndices_[patchi];
        const scalar moistureAvailability = moistureAvailabilities_[patchi];
        const scalar absorbedFraction =
            1 - exp(-0.6*leafAreaIndex);

        forAll(faceCells, facei)
        {
            const scalar magU = max(mag(Uc[facei]), SMALL);
            const scalar ra = 131.035*sqrt(canopyHeight/magU);
            const scalar hcm = (rhoa*Ra)/(p*Rv*(ra + rs));
            const scalar pvsat = saturationVapourPressure(Tc[facei]);
            const scalar wCell = max(wc[facei], scalar(0));
            const scalar pv = p*wCell/(Ra/Rv + wCell);
            const scalar evap =
                moistureAvailability*hcm*max(pvsat - pv, scalar(0));
            const scalar massFlow =
                0.5*evap*leafAreaIndex*faceAreas[facei];
            const scalar absorbedPower =
                absorbedFraction*solarFlux*faceAreas[facei];
            const scalar sensiblePower =
                (1 - moistureAvailability)*absorbedPower;
            const scalar heatPower = sensiblePower - lambda*massFlow;

            cells_.append(faceCells[facei]);
            moistureMassFlows_.append(massFlow);
            heatPowers_.append(heatPower);
            totalMoistureMassFlow_ += massFlow;
            totalHeatPower_ += heatPower;
        }
    }
}


Foam::tmp<Foam::volScalarField>
Foam::solvers::vegetationSourceModel::dragCoefficient
(
    const volScalarField& rho,
    const volVectorField& U
) const
{
    tmp<volScalarField> tDrag
    (
        new volScalarField
        (
            IOobject
            (
                "vegetationDragCoefficient",
                mesh_.time().name(),
                mesh_,
                IOobject::NO_READ,
                IOobject::NO_WRITE,
                false
            ),
            mesh_,
            dimensionedScalar
            (
                "zero",
                dimensionSet(1, -3, -1, 0, 0, 0, 0),
                0
            )
        )
    );
    volScalarField& drag = tDrag.ref();
    const scalar Cd = 0.2;

    forAll(patchIds_, patchi)
    {
        const fvPatch& patch = mesh_.boundary()[patchIds_[patchi]];
        const labelUList& faceCells = patch.faceCells();
        const scalar leafAreaDensity =
            leafAreaIndices_[patchi]/max(heights_[patchi], scalar(0.1));

        forAll(faceCells, facei)
        {
            const label celli = faceCells[facei];
            drag[celli] += Cd*leafAreaDensity*rho[celli]*max(mag(U[celli]), SMALL);
        }
    }

    drag.correctBoundaryConditions();
    return tDrag;
}


void Foam::solvers::vegetationSourceModel::addMomentumSup
(
    fvVectorMatrix& eqn,
    const volScalarField& rho,
    const volVectorField& U
) const
{
    if (!active_)
    {
        return;
    }

    eqn += fvm::SuSp(dragCoefficient(rho, U), U);
}


void Foam::solvers::vegetationSourceModel::addEnergySup
(
    fvScalarMatrix& eqn
) const
{
    if (!active_ || cells_.empty())
    {
        return;
    }

    if (!sourceLogged_)
    {
        Info<< "Applying vegetationModel source terms with heat power "
            << totalHeatPower_ << " W and moisture source "
            << totalMoistureMassFlow_ << " kg/s" << endl;
        sourceLogged_ = true;
    }

    scalarField& eqnSource = eqn.source();
    forAll(cells_, i)
    {
        eqnSource[cells_[i]] += heatPowers_[i];
    }
}


void Foam::solvers::vegetationSourceModel::addMoistureSup
(
    fvScalarMatrix& eqn
) const
{
    if (!active_ || cells_.empty())
    {
        return;
    }

    scalarField& eqnSource = eqn.source();
    forAll(cells_, i)
    {
        eqnSource[cells_[i]] += moistureMassFlows_[i];
    }
}


// ************************************************************************* //
